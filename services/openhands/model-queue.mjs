import { createServer, request } from "node:http";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

export function createModelQueueServer({
  upstreamBase = process.env.OPENHANDS_MODEL_SERVER_URL || "http://llama-server:8080",
  upstreamModel = process.env.MODEL_QUEUE_UPSTREAM_MODEL || "",
  backendAlias = process.env.MODEL_QUEUE_BACKEND_ALIAS || "",
  contextCeiling = Number(process.env.CONTEXT_SIZE || 1000000),
} = {}) {
  const contexts = new Set([4096, 8192, 16384, 32768, 49152, 65536, 81920, 98304,
    100000, 131072, 163840, 196608, 200000, 229376, 245760, 250000,
    300000, 350000, 400000, 450000, 500000, 550000, 600000, 650000,
    700000, 750000, 800000, 850000, 900000, 950000, 1000000]
    .filter((size) => size <= contextCeiling));
  contexts.add(contextCeiling);
  const pending = [];
  let active = false;

  function pump() {
    if (active || pending.length === 0) return;
    active = true;
    const job = pending.shift();
    if (job.cancelled) {
      active = false;
      pump();
      return;
    }
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      active = false;
      pump();
    };
    const headers = { ...job.req.headers };
    const upstream = request(new URL(job.req.url || "/", upstreamBase), {
      method: job.req.method,
      headers,
    }, (response) => {
      job.res.writeHead(response.statusCode || 502, response.headers);
      response.pipe(job.res);
      response.once("end", finish);
      response.once("error", finish);
    });
    upstream.once("error", (error) => {
      if (!job.res.headersSent) {
        job.res.writeHead(502, { "Content-Type": "application/json" });
        job.res.end(JSON.stringify({ error: { message: `Model backend unavailable: ${error.message}` } }));
      } else job.res.destroy(error);
      finish();
    });
    job.res.once("close", () => {
      if (!job.res.writableEnded) upstream.destroy();
      finish();
    });
    if (job.req.method !== "POST" || !job.req.url?.startsWith("/v1/")) {
      job.req.pipe(upstream);
      return;
    }
    const chunks = [];
    let bytes = 0;
    job.req.on("data", (chunk) => {
      bytes += chunk.length;
      if (bytes > 100 * 1024 * 1024) {
        job.req.destroy();
        if (!job.res.headersSent) {
          job.res.writeHead(413, { "Content-Type": "application/json" });
          job.res.end(JSON.stringify({ error: { message: "Model request body exceeds 100 MiB." } }));
        }
        upstream.destroy();
        finish();
        return;
      }
      chunks.push(chunk);
    });
    job.req.once("end", () => {
      const body = Buffer.concat(chunks);
      try {
        const payload = JSON.parse(body.toString("utf8"));
        if (payload && typeof payload === "object" && !Array.isArray(payload) && "model" in payload) {
          const requestedModel = String(payload.model);
          const supported = requestedModel === backendAlias
            || requestedModel === "local-model"
            || requestedModel.startsWith(`openhands-${backendAlias}-`);
          if (upstreamModel && backendAlias && !supported) {
            job.res.writeHead(400, { "Content-Type": "application/json" });
            job.res.end(JSON.stringify({
              error: { message: `The ${backendAlias} backend only serves its configured model. Select ${backendAlias} or switch to CUDA/llama.cpp.` },
            }));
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
              job.res.writeHead(400, { "Content-Type": "application/json" });
              job.res.end(JSON.stringify({ error: { message: "Unsupported context window for this model backend." } }));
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
    job.req.once("error", () => { upstream.destroy(); finish(); });
  }

  return createServer((req, res) => {
    const job = { req, res, cancelled: false };
    req.once("aborted", () => { job.cancelled = true; });
    res.once("close", () => { if (pending.includes(job)) job.cancelled = true; });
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
