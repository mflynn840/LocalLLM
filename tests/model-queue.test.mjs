import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { createModelQueueServer } from "../services/openhands/model-queue.mjs";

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
  });
  const queuePort = await listen(queue);
  t.after(async () => { await Promise.all([close(queue), close(backend)]); });

  const response = await fetch(`http://127.0.0.1:${queuePort}/v1/chat/completions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "openhands-qwen3.8-flash-next-qIQ3_XXS-ctx120000",
      messages: [{ role: "user", content: "Keep the prompt intact." }],
      stream: true,
    }),
  });

  assert.equal(response.status, 200);
  assert.equal(received.model, "qwen3.8-flash-next");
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
