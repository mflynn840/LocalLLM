import { createServer, request } from "node:http";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

function positiveInteger(value, fallback) {
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : fallback;
}

function nonNegativeInteger(value, fallback) {
  const number = Number(value);
  return Number.isSafeInteger(number) && number >= 0 ? number : fallback;
}

function concurrencyLimit(value, fallback) {
  return Math.min(8, positiveInteger(value, fallback));
}

export function createModelQueueServer({
  upstreamBase = process.env.OPENHANDS_MODEL_SERVER_URL || "http://llama-server:8080",
  upstreamModel = process.env.MODEL_QUEUE_UPSTREAM_MODEL || "",
  backendAlias = process.env.MODEL_QUEUE_BACKEND_ALIAS || "",
  contextCeiling = Number(process.env.CONTEXT_SIZE || 1000000),
  maxQueueDepth = positiveInteger(process.env.MODEL_QUEUE_MAX_QUEUE_DEPTH, 8),
  priorityQueueReserve = nonNegativeInteger(process.env.MODEL_QUEUE_PRIORITY_QUEUE_RESERVE, 2),
  maxConcurrency = concurrencyLimit(
    process.env.MODEL_QUEUE_CONCURRENCY,
    positiveInteger(process.env.STRATA_PARALLEL, 1),
  ),
  queueWaitTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_WAIT_TIMEOUT_MS, 60000),
  bodyTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_BODY_TIMEOUT_MS, 30000),
  requestTimeoutMs = positiveInteger(
    process.env.MODEL_QUEUE_REQUEST_TIMEOUT_MS,
    positiveInteger(process.env.OPENHANDS_LLM_TIMEOUT, 500) * 1000 + 5000,
  ),
  streamIdleTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_STREAM_IDLE_TIMEOUT_MS, 90000),
  maxRequestBodyBytes = positiveInteger(process.env.MODEL_QUEUE_MAX_BODY_BYTES, 100 * 1024 * 1024),
  maxBufferedBodyBytes = positiveInteger(
    process.env.MODEL_QUEUE_MAX_BUFFERED_BODY_BYTES,
    256 * 1024 * 1024,
  ),
} = {}) {
  const contexts = new Set([4096, 8192, 16384, 32768, 49152, 65536, 81920, 98304,
    100000, 131072, 163840, 196608, 200000, 229376, 245760, 250000,
    300000, 350000, 400000, 450000, 500000, 550000, 600000, 650000,
    700000, 750000, 800000, 850000, 900000, 950000, 1000000]
    .filter((size) => size <= contextCeiling));
  contexts.add(contextCeiling);
  const pending = [];
  const active = new Set();
  let bufferedBodyBytes = 0;

  function insertByPriority(job) {
    const backgroundIndex = pending.findIndex((queued) => queued.priority > job.priority);
    if (backgroundIndex < 0) pending.push(job);
    else pending.splice(backgroundIndex, 0, job);
  }

  function writeError(job, status, message) {
    if (job.res.destroyed || job.res.writableEnded) return;
    if (!job.res.headersSent) {
      job.res.writeHead(status, { "Content-Type": "application/json" });
      job.res.end(JSON.stringify({ error: { message } }));
      return;
    }
    const contentType = job.responseContentType || job.res.getHeader("content-type") || "";
    if (String(contentType).includes("text/event-stream")) {
      job.res.write(`event: error\ndata: ${JSON.stringify({ error: { message } })}\n\n`);
      job.res.end();
    } else {
      job.res.destroy();
    }
  }

  function drainOrCloseRequest(req, res) {
    req.resume();
    res.once("finish", () => {
      if (!req.complete && !req.destroyed) req.destroy();
    });
  }

  function removePending(job) {
    const index = pending.indexOf(job);
    if (index >= 0) pending.splice(index, 1);
  }

  function releaseBufferedBody(job) {
    if (job.bufferedBytes > 0) {
      bufferedBodyBytes = Math.max(0, bufferedBodyBytes - job.bufferedBytes);
      job.bufferedBytes = 0;
    }
    job.bodyChunks = [];
    job.body = undefined;
  }

  function rejectQueuedBody(job, status, message) {
    if (job.cancelled || job.started) return;
    job.bodyRejected = true;
    job.cancelled = true;
    clearTimeout(job.bodyArrivalTimer);
    clearTimeout(job.queueTimer);
    removePending(job);
    releaseBufferedBody(job);
    drainOrCloseRequest(job.req, job.res);
    writeError(job, status, message);
    pump();
  }

  function collectQueuedBody(job) {
    job.bodyChunks = [];
    job.bufferedBytes = 0;
    job.bodyReady = false;
    job.bodyRejected = false;

    const resetBodyTimer = () => {
      clearTimeout(job.bodyArrivalTimer);
      job.bodyArrivalTimer = setTimeout(() => {
        if (job.req.complete || job.started || job.cancelled) return;
        rejectQueuedBody(
          job,
          408,
          `The model request body did not finish within ${bodyTimeoutMs} ms without progress.`,
        );
      }, bodyTimeoutMs);
      job.bodyArrivalTimer.unref?.();
    };

    resetBodyTimer();
    job.req.on("data", (chunk) => {
      if (job.bodyRejected || job.cancelled) return;
      if (job.bufferedBytes + chunk.length > maxRequestBodyBytes) {
        rejectQueuedBody(job, 413, `Model request body exceeds ${maxRequestBodyBytes} bytes.`);
        return;
      }
      if (bufferedBodyBytes + chunk.length > maxBufferedBodyBytes) {
        rejectQueuedBody(
          job,
          503,
          `Model queue buffered-body limit reached (${maxBufferedBodyBytes} bytes); retry when a slot is free.`,
        );
        return;
      }
      job.bodyChunks.push(chunk);
      job.bufferedBytes += chunk.length;
      bufferedBodyBytes += chunk.length;
      resetBodyTimer();
    });
    job.req.once("end", () => {
      clearTimeout(job.bodyArrivalTimer);
      if (job.bodyRejected || job.cancelled) return;
      job.body = Buffer.concat(job.bodyChunks, job.bufferedBytes);
      job.bodyChunks = [];
      job.bodyReady = true;
      pump();
    });
    job.req.once("error", () => {
      if (job.started) return;
      job.cancelled = true;
      clearTimeout(job.bodyArrivalTimer);
      clearTimeout(job.queueTimer);
      removePending(job);
      releaseBufferedBody(job);
      pump();
    });
  }

  function pump() {
    while (active.size < maxConcurrency) {
      const readyIndex = pending.findIndex((job) => job.bodyReady);
      if (readyIndex < 0) break;
      const [job] = pending.splice(readyIndex, 1);
      clearTimeout(job.queueTimer);
      clearTimeout(job.bodyArrivalTimer);
      job.started = true;
      if (job.cancelled || job.res.destroyed) {
        releaseBufferedBody(job);
        continue;
      }
      active.add(job);

      let finished = false;
      let requestTimer;
      let idleTimer;
      let response;
      let upstream;
      const finish = () => {
        if (finished) return;
        finished = true;
        clearTimeout(requestTimer);
        clearTimeout(idleTimer);
        releaseBufferedBody(job);
        active.delete(job);
        pump();
      };
      const fail = (status, message) => {
        response?.unpipe(job.res);
        response?.destroy();
        upstream?.destroy();
        writeError(job, status, message);
        finish();
      };
      const resetIdleTimer = () => {
        clearTimeout(idleTimer);
        idleTimer = setTimeout(() => {
          fail(504, `Model stream made no progress for ${streamIdleTimeoutMs} ms.`);
        }, streamIdleTimeoutMs);
      };

      const upstreamHeaders = { ...job.req.headers };
      delete upstreamHeaders["x-openhands-priority"];
      delete upstreamHeaders["x-openhands-subagent-model"];
      upstream = request(new URL(job.req.url || "/", upstreamBase), {
        method: job.req.method,
        headers: upstreamHeaders,
      }, (incoming) => {
        clearTimeout(requestTimer);
        response = incoming;
        job.responseContentType = incoming.headers["content-type"];
        job.res.writeHead(incoming.statusCode || 502, incoming.headers);
        incoming.on("data", resetIdleTimer);
        incoming.once("end", finish);
        incoming.once("error", () => {
          if (!finished) fail(504, "The model response ended unexpectedly.");
        });
        incoming.once("close", () => {
          if (!incoming.complete && !finished) {
            fail(504, "The model response closed before it completed.");
          }
        });
        resetIdleTimer();
        incoming.pipe(job.res);
      });
      requestTimer = setTimeout(() => {
        fail(504, `The model backend did not respond within ${requestTimeoutMs} ms.`);
      }, requestTimeoutMs);
      upstream.once("error", (error) => {
        if (!finished) {
          writeError(job, 502, `Model backend unavailable: ${error.message}`);
          finish();
        }
      });
      job.res.once("close", () => {
        if (!job.res.writableEnded) {
          job.cancelled = true;
          upstream.destroy();
          finish();
        }
      });
      job.req.once("aborted", () => {
        job.cancelled = true;
        upstream.destroy();
        finish();
      });
      job.req.once("error", () => {
        upstream.destroy();
        finish();
      });

      if (job.req.method !== "POST" || !job.req.url?.startsWith("/v1/")) {
        job.req.pipe(upstream);
        continue;
      }

      const body = job.body || Buffer.alloc(0);
      try {
        const payload = JSON.parse(body.toString("utf8"));
        if (payload && typeof payload === "object" && !Array.isArray(payload) && "model" in payload) {
          const requestedModel = String(payload.model);
          const supported = requestedModel === backendAlias
            || requestedModel === "local-model"
            || requestedModel.startsWith(`openhands-${backendAlias}-`);
          if (upstreamModel && backendAlias && !supported) {
            writeError(job, 400, `The ${backendAlias} backend only serves its configured model. Select ${backendAlias} or switch to CUDA/llama.cpp.`);
            upstream.destroy();
            finish();
            continue;
          }
          const modelContext = /-ctx(\d+)$/.exec(requestedModel)?.[1];
          const context = payload.local_context_size
            ?? payload.extra_body?.local_context_size
            ?? (modelContext === undefined ? undefined : Number(modelContext));
          delete payload.local_context_size;
          if (payload.extra_body && typeof payload.extra_body === "object") {
            delete payload.extra_body.local_context_size;
          }
          if (context !== undefined) {
            const preset = /^openhands-[a-zA-Z0-9._-]+-ctx\d+$/.test(requestedModel);
            if (!Number.isInteger(context) || !contexts.has(context)
                || (!upstreamModel && !preset)) {
              writeError(
                job,
                400,
                `Requested context ${context} is not available; this model server supports windows up to ${contextCeiling} tokens. ` +
                "Reduce the conversation context or use a backend with a larger configured window.",
              );
              upstream.destroy();
              finish();
              continue;
            }
            if (!upstreamModel) payload.model = requestedModel.replace(/-ctx\d+$/, `-ctx${context}`);
          }
          if (upstreamModel) payload.model = upstreamModel;
          const rewritten = Buffer.from(JSON.stringify(payload));
          upstream.removeHeader("transfer-encoding");
          upstream.setHeader("content-length", String(rewritten.length));
          upstream.write(rewritten);
        } else {
          upstream.write(body);
        }
      } catch {
        upstream.write(body);
      }
      upstream.end();
    }
  }

  return createServer((req, res) => {
    if (req.method === "GET" && req.url === "/health") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({
        status: "ok",
        concurrency: { configured: maxConcurrency, active: active.size, queued: pending.length },
        context_ceiling: contextCeiling,
      }));
      return;
    }
    const priority = req.headers["x-openhands-priority"] === "background" ? 1 : 0;
    if (pending.length >= maxQueueDepth &&
        (priority > 0 || pending.length >= maxQueueDepth + priorityQueueReserve)) {
      res.writeHead(503, { "Content-Type": "application/json", "Retry-After": "1" });
      drainOrCloseRequest(req, res);
      res.end(JSON.stringify({
        error: {
          message: `Model inference queue is full (${maxConcurrency} active slot(s), ${maxQueueDepth} queued request limit); retry when a slot is free.`,
        },
      }));
      return;
    }
    const job = {
      req,
      res,
      cancelled: false,
      started: false,
      queueTimer: undefined,
      bodyArrivalTimer: undefined,
      bodyReady: !(req.method === "POST" && req.url?.startsWith("/v1/")),
      bodyChunks: [],
      bufferedBytes: 0,
      // Requests from subagents opt into background priority; ordinary parent
      // and user requests retain FIFO priority ahead of queued child work.
      priority,
    };
    req.once("aborted", () => {
      job.cancelled = true;
      clearTimeout(job.queueTimer);
      clearTimeout(job.bodyArrivalTimer);
      if (!job.started) {
        removePending(job);
        releaseBufferedBody(job);
        pump();
      }
    });
    res.once("close", () => {
      if (!job.started) {
        job.cancelled = true;
        clearTimeout(job.queueTimer);
        clearTimeout(job.bodyArrivalTimer);
        removePending(job);
        releaseBufferedBody(job);
        pump();
      }
    });
    job.queueTimer = setTimeout(() => {
      if (job.cancelled || job.started) return;
      job.cancelled = true;
      clearTimeout(job.bodyArrivalTimer);
      removePending(job);
      releaseBufferedBody(job);
      drainOrCloseRequest(job.req, job.res);
      writeError(job, 504, `Model request waited longer than ${queueWaitTimeoutMs} ms in the queue.`);
      pump();
    }, queueWaitTimeoutMs);
    insertByPriority(job);
    if (!job.bodyReady) {
      const contentLength = Number(req.headers["content-length"]);
      if (Number.isFinite(contentLength) && contentLength > maxRequestBodyBytes) {
        rejectQueuedBody(job, 413, `Model request body exceeds ${maxRequestBodyBytes} bytes.`);
        return;
      }
      collectQueuedBody(job);
    }
    pump();
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const port = Number(process.env.PORT || 8080);
  createModelQueueServer().listen(port, "0.0.0.0", () => {
    console.log(`Model queue listening on ${port}`);
  });
}
