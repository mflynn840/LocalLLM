import { createServer, request } from "node:http";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

function positiveInteger(value, fallback) {
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : fallback;
}

export function createModelQueueServer({
  upstreamBase = process.env.OPENHANDS_MODEL_SERVER_URL || "http://llama-server:8080",
  upstreamModel = process.env.MODEL_QUEUE_UPSTREAM_MODEL || "",
  backendAlias = process.env.MODEL_QUEUE_BACKEND_ALIAS || "",
  contextCeiling = Number(process.env.CONTEXT_SIZE || 1000000),
  maxQueueDepth = positiveInteger(process.env.MODEL_QUEUE_MAX_QUEUE_DEPTH, 8),
  queueWaitTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_WAIT_TIMEOUT_MS, 60000),
  bodyTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_BODY_TIMEOUT_MS, 30000),
  requestTimeoutMs = positiveInteger(
    process.env.MODEL_QUEUE_REQUEST_TIMEOUT_MS,
    positiveInteger(process.env.OPENHANDS_LLM_TIMEOUT, 500) * 1000 + 5000,
  ),
  streamIdleTimeoutMs = positiveInteger(process.env.MODEL_QUEUE_STREAM_IDLE_TIMEOUT_MS, 90000),
  maxRequestBodyBytes = positiveInteger(process.env.MODEL_QUEUE_MAX_BODY_BYTES, 100 * 1024 * 1024),
} = {}) {
  const contexts = new Set([4096, 8192, 16384, 32768, 49152, 65536, 81920, 98304,
    100000, 131072, 163840, 196608, 200000, 229376, 245760, 250000,
    300000, 350000, 400000, 450000, 500000, 550000, 600000, 650000,
    700000, 750000, 800000, 850000, 900000, 950000, 1000000]
    .filter((size) => size <= contextCeiling));
  contexts.add(contextCeiling);
  const pending = [];
  let active = false;

  function writeError(job, status, message) {
    if (job.res.destroyed || job.res.writableEnded) return;
    if (!job.res.headersSent) {
      job.res.writeHead(status, { "Content-Type": "application/json" });
      job.res.end(JSON.stringify({ error: { message } }));
      return;
    }
    if (String(job.res.getHeader("content-type") || "").includes("text/event-stream")) {
      job.res.write(`event: error\ndata: ${JSON.stringify({ error: { message } })}\n\n`);
      job.res.end();
    } else {
      job.res.destroy();
    }
  }

  function pump() {
    if (active || pending.length === 0) return;
    active = true;
    const job = pending.shift();
    clearTimeout(job.queueTimer);
    job.started = true;
    if (job.cancelled || job.res.destroyed) {
      active = false;
      pump();
      return;
    }

    let finished = false;
    let requestTimer;
    let bodyTimer;
    let idleTimer;
    let response;
    let upstream;
    const finish = () => {
      if (finished) return;
      finished = true;
      clearTimeout(requestTimer);
      clearTimeout(bodyTimer);
      clearTimeout(idleTimer);
      active = false;
      pump();
    };
    const fail = (status, message) => {
      writeError(job, status, message);
      response?.destroy();
      upstream?.destroy();
      finish();
    };
    const resetIdleTimer = () => {
      clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        fail(504, `Model stream made no progress for ${streamIdleTimeoutMs} ms.`);
      }, streamIdleTimeoutMs);
    };

    upstream = request(new URL(job.req.url || "/", upstreamBase), {
      method: job.req.method,
      headers: { ...job.req.headers },
    }, (incoming) => {
      clearTimeout(requestTimer);
      response = incoming;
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
    bodyTimer = setTimeout(() => {
      job.req.resume();
      fail(408, `The model request body did not finish within ${bodyTimeoutMs} ms.`);
    }, bodyTimeoutMs);
    job.req.once("end", () => clearTimeout(bodyTimer));
    job.req.once("error", () => {
      upstream.destroy();
      finish();
    });

    if (job.req.method !== "POST" || !job.req.url?.startsWith("/v1/")) {
      job.req.pipe(upstream);
      return;
    }

    const chunks = [];
    let bytes = 0;
    let bodyRejected = false;
    job.req.on("data", (chunk) => {
      if (bodyRejected) return;
      bytes += chunk.length;
      if (bytes > maxRequestBodyBytes) {
        bodyRejected = true;
        job.req.resume();
        writeError(job, 413, `Model request body exceeds ${maxRequestBodyBytes} bytes.`);
        upstream.destroy();
        finish();
        return;
      }
      chunks.push(chunk);
    });
    job.req.once("end", () => {
      if (bodyRejected || finished) return;
      clearTimeout(bodyTimer);
      const body = Buffer.concat(chunks);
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
            return;
          }
          const context = payload.local_context_size ?? payload.extra_body?.local_context_size;
          delete payload.local_context_size;
          if (payload.extra_body && typeof payload.extra_body === "object") {
            delete payload.extra_body.local_context_size;
          }
          if (context !== undefined) {
            const preset = /^openhands-[a-zA-Z0-9._-]+-ctx\d+$/.test(requestedModel);
            if (!Number.isInteger(context) || !contexts.has(context)
                || (!upstreamModel && !preset)) {
              writeError(job, 400, "Unsupported context window for this model backend.");
              upstream.destroy();
              finish();
              return;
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
    });
  }

  return createServer((req, res) => {
    if (pending.length >= maxQueueDepth) {
      res.writeHead(503, { "Content-Type": "application/json", "Retry-After": "1" });
      res.end(JSON.stringify({ error: { message: "Model request queue is full; retry shortly." } }));
      req.resume();
      return;
    }
    const job = { req, res, cancelled: false, started: false, queueTimer: undefined };
    req.once("aborted", () => { job.cancelled = true; });
    res.once("close", () => {
      if (!job.started) {
        job.cancelled = true;
        clearTimeout(job.queueTimer);
      }
    });
    job.queueTimer = setTimeout(() => {
      job.cancelled = true;
      const index = pending.indexOf(job);
      if (index >= 0) pending.splice(index, 1);
      writeError(job, 504, `Model request waited longer than ${queueWaitTimeoutMs} ms in the queue.`);
      pump();
    }, queueWaitTimeoutMs);
    pending.push(job);
    pump();
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const port = Number(process.env.PORT || 8080);
  createModelQueueServer().listen(port, "0.0.0.0", () => {
    console.log(`Model queue listening on ${port}`);
  });
}
