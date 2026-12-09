import assert from "node:assert/strict";
import { createServer, request as httpRequest } from "node:http";
import test from "node:test";
import { createModelQueueServer } from "../../../services/openhands/model-queue.mjs";

function listen(server) {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      server.removeListener("error", reject);
      resolve(server.address().port);
    });
  });
}

function close(server) {
  return new Promise((resolve) => {
    server.close(() => resolve());
    server.closeAllConnections?.();
  });
}

function postJson(port, payload, options = {}) {
  return fetch(`http://127.0.0.1:${port}/v1/chat/completions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: "local-model", messages: [{ role: "user", content: payload }] }),
    ...options,
  });
}

function postPartial(port, body) {
  return new Promise((resolve, reject) => {
    let responseStarted = false;
    const req = httpRequest({
      host: "127.0.0.1", port, path: "/v1/chat/completions", method: "POST",
      headers: { "Content-Type": "application/json" },
    }, (res) => {
      responseStarted = true;
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => {
        req.destroy();
        resolve({ status: res.statusCode, body: Buffer.concat(chunks).toString("utf8") });
      });
    });
    req.once("error", (error) => { if (!responseStarted) reject(error); });
    req.write(body);
  });
}

function postChunked(port, body, chunkSize, delayMs) {
  return new Promise((resolve, reject) => {
    let responseStarted = false;
    const req = httpRequest({
      host: "127.0.0.1", port, path: "/v1/chat/completions", method: "POST",
      headers: { "Content-Type": "application/json" },
    }, (res) => {
      responseStarted = true;
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => resolve({
        status: res.statusCode,
        body: Buffer.concat(chunks).toString("utf8"),
      }));
    });
    req.once("error", (error) => { if (!responseStarted) reject(error); });
    void (async () => {
      try {
        for (let offset = 0; offset < body.length; offset += chunkSize) {
          if (!req.write(body.subarray(offset, offset + chunkSize))) {
            await new Promise((drain) => req.once("drain", drain));
          }
          await new Promise((delay) => setTimeout(delay, delayMs));
        }
        req.end();
      } catch (error) {
        req.destroy(error);
      }
    })();
  });
}

test("serializes chat requests and preserves the selected model and prompt", async (t) => {
  const received = [];
  let active = 0;
  let maxActive = 0;
  let signalFirstRequest;
  const firstRequest = new Promise((resolve) => { signalFirstRequest = resolve; });
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const request = JSON.parse(body);
      received.push(request);
      if (received.length === 1) signalFirstRequest();
      active += 1;
      maxActive = Math.max(maxActive, active);
      res.writeHead(200, { "Content-Type": "text/event-stream" });
      res.write(`data: ${JSON.stringify({ model: request.model, prompt: request.messages[0].content })}\n\n`);
      setTimeout(() => {
        res.end("data: [DONE]\n\n");
        active -= 1;
      }, 35);
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({ upstreamBase: `http://127.0.0.1:${backendPort}` });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const jobs = [
    { model: "qwen3.8-27b", prompt: "first prompt" },
    { model: "gemma-4-12b", prompt: "second prompt" },
    { model: "qwen3.8-27b-heretic-ara", prompt: "third prompt" },
  ];
  const send = (job) => fetch(`http://127.0.0.1:${queuePort}/v1/chat/completions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: job.model, messages: [{ role: "user", content: job.prompt }], stream: true }),
    });
  const first = send(jobs[0]);
  await firstRequest;
  const second = send(jobs[1]);
  const third = send(jobs[2]);
  const responses = await Promise.all([first, second, third].map(async (request) => {
    const response = await request;
    assert.equal(response.status, 200);
    return response.text();
  }));

  assert.equal(maxActive, 1);
  assert.deepEqual(received, jobs.map((job) => ({
    model: job.model,
    messages: [{ role: "user", content: job.prompt }],
    stream: true,
  })));
  for (let index = 0; index < jobs.length; index += 1) {
    assert.match(responses[index], new RegExp(`"model":"${jobs[index].model}"`));
    assert.match(responses[index], new RegExp(`"prompt":"${jobs[index].prompt}"`));
    assert.match(responses[index], /data: \[DONE\]/);
  }
});

test("runs up to the configured inference-slot count and reports queue capacity", async (t) => {
  const received = [];
  let active = 0;
  let maxActive = 0;
  let signalSecondRequest;
  const secondRequest = new Promise((resolve) => { signalSecondRequest = resolve; });
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const payload = JSON.parse(body);
      const prompt = payload.messages[0].content;
      received.push(prompt);
      active += 1;
      maxActive = Math.max(maxActive, active);
      if (active === 2) signalSecondRequest();
      setTimeout(() => {
        active -= 1;
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ prompt }));
      }, 100);
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    maxConcurrency: 2,
    contextCeiling: 250000,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const health = await fetch(`http://127.0.0.1:${queuePort}/health`).then((response) => response.json());
  assert.deepEqual(health, {
    status: "ok",
    concurrency: { configured: 2, active: 0, queued: 0 },
    context_ceiling: 250000,
  });

  const requests = ["first", "second", "third"].map((prompt) => postJson(queuePort, prompt));
  await secondRequest;
  const responses = await Promise.all(requests.map(async (response) => {
    const result = await response;
    assert.equal(result.status, 200);
    return result.json();
  }));
  assert.equal(maxActive, 2);
  assert.deepEqual(received, ["first", "second", "third"]);
  assert.deepEqual(responses, [{ prompt: "first" }, { prompt: "second" }, { prompt: "third" }]);
});

test("can adapt the queued model id for a single-model inference backend", async (t) => {
  let received;
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      received = JSON.parse(body);
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ model: received.model }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    upstreamModel: "qwen3.8-flash-next",
    backendAlias: "qwen3.8-flash-next",
    contextCeiling: 250000,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const response = await fetch(`http://127.0.0.1:${queuePort}/v1/chat/completions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "openhands-qwen3.8-flash-next-qIQ3_XXS-ctx16384",
      local_context_size: 16384,
      messages: [{ role: "user", content: "Keep the prompt intact." }],
      stream: true,
    }),
  });

  assert.equal(response.status, 200);
  assert.equal(received.model, "qwen3.8-flash-next");
  assert.equal("local_context_size" in received, false);
  assert.equal(received.messages[0].content, "Keep the prompt intact.");
  assert.equal(received.stream, true);
});

test("rejects model selections unavailable on a single-model backend", async (t) => {
  const backend = createServer((_req, res) => {
    res.writeHead(500);
    res.end("unsupported request reached the model server");
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    upstreamModel: "qwen3.8-flash-next",
    backendAlias: "qwen3.8-flash-next",
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const response = await fetch(`http://127.0.0.1:${queuePort}/v1/chat/completions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: "gemma-4-12b", messages: [{ role: "user", content: "test" }] }),
  });
  assert.equal(response.status, 400);
  assert.match(await response.text(), /only serves its configured model/);
});

test("context selection preserves the model and quantization, strips the control, and keeps the queue usable after invalid input", async (t) => {
  const received = [];
  const backend = createServer((req, res) => {
    let body = "";
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      received.push(JSON.parse(body));
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify(received.at(-1)));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({ upstreamBase: `http://127.0.0.1:${backendPort}`, contextCeiling: 50000 });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });
  const model = "openhands-deepseek-v4-pro-qwen3.5-9b-heretic-qQ4_K_M-ctx50000";
  const send = (selection) => fetch(`http://127.0.0.1:${queuePort}/v1/chat/completions`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model, messages: [{ role: "user", content: "Preserve this prompt." }], ...selection }),
  });
  for (const size of [65536, 100000, 12345, "16384", 16384.5]) {
    const response = await send({ local_context_size: size });
    assert.equal(response.status, 400);
    await response.text();
  }
  assert.equal(received.length, 0);
  for (const selection of [{ local_context_size: 16384 }, { extra_body: { local_context_size: 16384, top_k: 20 } }]) {
    const response = await send(selection);
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.model, "openhands-deepseek-v4-pro-qwen3.5-9b-heretic-qQ4_K_M-ctx16384");
    assert.equal(body.messages[0].content, "Preserve this prompt.");
    assert.equal(body.local_context_size, undefined);
    assert.equal(body.extra_body?.local_context_size, undefined);
    if (selection.extra_body) assert.equal(body.extra_body.top_k, 20);
  }
});

test("a slow request body times out, oversized bodies are rejected, and the worker remains usable", async (t) => {
  let backendCalls = 0;
  const backend = createServer((req, res) => {
    backendCalls += 1;
    req.resume();
    req.once("end", () => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: true }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    bodyTimeoutMs: 40,
    requestTimeoutMs: 1000,
    maxRequestBodyBytes: 256,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const slowResult = await postPartial(queuePort, '{"model":"local-model"');
  assert.equal(slowResult.status, 408);
  assert.match(slowResult.body, /request body did not finish/);

  const oversized = await postJson(queuePort, "x".repeat(500));
  assert.equal(oversized.status, 413);
  assert.match(await oversized.text(), /request body exceeds 256 bytes/);

  const valid = await postJson(queuePort, "ok");
  assert.equal(valid.status, 200);
  assert.equal(await valid.json().then((body) => body.ok), true);
  assert.equal(backendCalls, 1);
});

test("a request body that stalls while queued expires before the active job finishes", async (t) => {
  let signalHeldRequest;
  const heldRequest = new Promise((resolve) => { signalHeldRequest = resolve; });
  let backendCalls = 0;
  const backend = createServer((req, res) => {
    backendCalls += 1;
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      if (JSON.parse(body).messages[0].content === "hold") {
        signalHeldRequest();
        return;
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: true }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    bodyTimeoutMs: 40,
    queueWaitTimeoutMs: 1000,
    requestTimeoutMs: 2000,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const controller = new AbortController();
  const active = postJson(queuePort, "hold", { signal: controller.signal }).catch((error) => error);
  await heldRequest;
  const queuedSlow = await postPartial(queuePort, '{"model":"local-model"');
  assert.equal(queuedSlow.status, 408);
  assert.match(queuedSlow.body, /request body did not finish within 40 ms/);

  controller.abort();
  assert.equal((await active).name, "AbortError");
  const recovered = await postJson(queuePort, "ok");
  assert.equal(recovered.status, 200);
  assert.equal(backendCalls, 2);
});

test("buffers a slowly uploaded model body while it waits in the inference queue", async (t) => {
  let signalHeldRequest;
  const heldRequest = new Promise((resolve) => { signalHeldRequest = resolve; });
  const received = [];
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const payload = JSON.parse(body);
      received.push(payload.messages[0].content.length);
      if (payload.messages[0].content === "hold") {
        signalHeldRequest();
        return;
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ received: payload.messages[0].content.length }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    maxConcurrency: 1,
    maxQueueDepth: 2,
    priorityQueueReserve: 0,
    bodyTimeoutMs: 80,
    queueWaitTimeoutMs: 5000,
    maxRequestBodyBytes: 2 * 1024 * 1024,
    maxBufferedBodyBytes: 3 * 1024 * 1024,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const controller = new AbortController();
  const active = postJson(queuePort, "hold", { signal: controller.signal }).catch((error) => error);
  await heldRequest;
  const message = "queued-" + "x".repeat(1024 * 1024);
  const body = Buffer.from(JSON.stringify({
    model: "local-model",
    messages: [{ role: "user", content: message }],
  }));
  const queued = postChunked(queuePort, body, 4096, 5);
  await new Promise((resolve) => setTimeout(resolve, 100));
  controller.abort();
  assert.equal((await active).name, "AbortError");
  const response = await queued;
  assert.equal(response.status, 200);
  assert.deepEqual(JSON.parse(response.body), { received: message.length });
  assert.deepEqual(received, [4, message.length]);
});

test("queue depth is capped and disconnecting the active client releases the worker", async (t) => {
  let signalHeldRequest;
  const heldRequest = new Promise((resolve) => { signalHeldRequest = resolve; });
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const payload = JSON.parse(body);
      if (payload.messages[0].content === "hold") {
        signalHeldRequest();
        return;
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ received: payload.messages[0].content }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    maxQueueDepth: 1,
    priorityQueueReserve: 0,
    queueWaitTimeoutMs: 1000,
    requestTimeoutMs: 5000,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const controller = new AbortController();
  const active = postJson(queuePort, "hold", { signal: controller.signal }).catch((error) => error);
  await heldRequest;
  const queued = postJson(queuePort, "queued");
  await new Promise((resolve) => setTimeout(resolve, 25));
  const overflow = await postJson(queuePort, "overflow");
  assert.equal(overflow.status, 503);
  assert.equal(overflow.headers.get("retry-after"), "1");
  await overflow.text();

  controller.abort();
  const aborted = await active;
  assert.equal(aborted.name, "AbortError");
  const recovered = await queued;
  assert.equal(recovered.status, 200);
  assert.deepEqual(await recovered.json(), { received: "queued" });
});

test("queue wait expiry returns 504 and a stalled upstream timeout releases the worker", async (t) => {
  let signalHeldRequest;
  const heldRequest = new Promise((resolve) => { signalHeldRequest = resolve; });
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const payload = JSON.parse(body);
      const content = payload.messages[0].content;
      if (content === "hold") {
        signalHeldRequest();
        return;
      }
      if (content === "slow-upstream") return;
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ received: content }));
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    queueWaitTimeoutMs: 60,
    requestTimeoutMs: 500,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const controller = new AbortController();
  const active = postJson(queuePort, "hold", { signal: controller.signal }).catch((error) => error);
  await heldRequest;
  const expired = await postJson(queuePort, "queued");
  assert.equal(expired.status, 504);
  assert.match(await expired.text(), /waited longer than 60 ms/);
  controller.abort();
  assert.equal((await active).name, "AbortError");

  const stalled = await postJson(queuePort, "slow-upstream");
  assert.equal(stalled.status, 504);
  assert.match(await stalled.text(), /did not respond within 500 ms/);
  const recovered = await postJson(queuePort, "ok");
  assert.equal(recovered.status, 200);
  assert.deepEqual(await recovered.json(), { received: "ok" });
});

test("an idle SSE response emits an error and releases the worker", async (t) => {
  const backend = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      const payload = JSON.parse(body);
      if (payload.messages[0].content === "stall") {
        res.writeHead(200, { "Content-Type": "text/event-stream" });
        res.write("data: started\n\n");
        return;
      }
      res.writeHead(200, { "Content-Type": "text/event-stream" });
      res.end("data: [DONE]\n\n");
    });
  });
  const backendPort = await listen(backend);
  const queue = createModelQueueServer({
    upstreamBase: `http://127.0.0.1:${backendPort}`,
    requestTimeoutMs: 1000,
    streamIdleTimeoutMs: 50,
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const stalled = await postJson(queuePort, "stall");
  assert.equal(stalled.status, 200);
  const stream = await stalled.text();
  assert.match(stream, /data: started/);
  assert.match(stream, /event: error/);
  assert.match(stream, /stream made no progress for 50 ms/);

  const recovered = await postJson(queuePort, "ok");
  assert.equal(recovered.status, 200);
  assert.equal(await recovered.text(), "data: [DONE]\n\n");
});
