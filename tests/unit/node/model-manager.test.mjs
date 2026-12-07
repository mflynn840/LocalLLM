import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtemp, mkdir, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test, { after } from "node:test";

const originalEnv = Object.fromEntries([
  "LOCAL_BACKEND_API_KEY", "OPENHANDS_MODEL_SERVER_URL", "OPENHANDS_MODEL_SERVER_API_KEY",
  "OPENHANDS_MODEL_CATALOG_PATH", "OPENHANDS_MODELS_ROOT", "OPENHANDS_DEFAULT_MODEL_ALIAS",
  "OPENHANDS_DEFAULT_CONTEXT", "OPENHANDS_MODEL_CONTEXT_MAX", "OPENHANDS_QWEN4_CONTEXT_MAX",
  "OPENHANDS_MODEL_DOWNLOADS_SUPPORTED", "OPENHANDS_MODEL_QUEUE_SINGLE_MODEL",
  "MODEL_QUEUE_BACKEND_ALIAS", "MODEL_QUEUE_BACKEND_QUANT", "LLM_BASE_URL", "LLM_API_KEY", "CONTEXT_SIZE",
].map((key) => [key, process.env[key]]));

const workspace = await mkdtemp(join(tmpdir(), "local-model-manager-test-"));
const modelsRoot = join(workspace, "models");
await mkdir(join(modelsRoot, "qwen4"), { recursive: true });
await mkdir(join(modelsRoot, "qwen3"), { recursive: true });
await writeFile(join(modelsRoot, "qwen4", "model.Q4_K_M.gguf"), "qwen4");
await writeFile(join(modelsRoot, "qwen3", "model.Q3_K_M.gguf"), "qwen3");
const catalogPath = join(workspace, "models.tsv");
await writeFile(catalogPath, [
  "qwen4-35b-a3b-heretic|Qwen4 Heretic|repo/qwen4|qwen4|Q4_K_M|Q4_K_M,IQ4_XS",
  "qwen3-coder-30b-a3b|Qwen3 Coder|repo/qwen3|qwen3|Q3_K_M|Q3_K_M",
].join("\n"));

let downloadCalls = 0;
const modelServer = createServer((req, res) => {
  if (req.method === "GET" && req.url === "/models") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ data: [] }));
    return;
  }
  if (req.method === "POST" && req.url === "/models") {
    downloadCalls += 1;
    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ detail: "No route for this model on the active backend." }));
    return;
  }
  res.writeHead(404).end();
});
const listen = (server) => new Promise((resolve, reject) => {
  server.once("error", reject);
  server.listen(0, "127.0.0.1", () => {
    server.removeListener("error", reject);
    resolve(server.address().port);
  });
});
const modelPort = await listen(modelServer);
const routerServer = createServer((req, res) => {
  assert.equal(req.url, "/v1/models");
  assert.equal(req.headers.authorization, "Bearer test-llm-key");
  res.writeHead(200, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ data: [
    { id: "local-model" },
    { id: "openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx32768" },
  ] }));
});
const routerPort = await listen(routerServer);

Object.assign(process.env, {
  LOCAL_BACKEND_API_KEY: "test-session-key",
  OPENHANDS_MODEL_SERVER_URL: `http://127.0.0.1:${modelPort}`,
  OPENHANDS_MODEL_SERVER_API_KEY: "",
  OPENHANDS_MODEL_CATALOG_PATH: catalogPath,
  OPENHANDS_MODELS_ROOT: modelsRoot,
  OPENHANDS_DEFAULT_MODEL_ALIAS: "qwen4-35b-a3b-heretic",
  OPENHANDS_DEFAULT_CONTEXT: "32768",
  OPENHANDS_MODEL_QUEUE_SINGLE_MODEL: "true",
  MODEL_QUEUE_BACKEND_ALIAS: "qwen4-35b-a3b-heretic",
  MODEL_QUEUE_BACKEND_QUANT: "Q4_K_M",
  OPENHANDS_MODEL_CONTEXT_MAX: "250000",
  OPENHANDS_QWEN4_CONTEXT_MAX: "250000",
  LLM_BASE_URL: `http://127.0.0.1:${routerPort}/v1`,
  LLM_API_KEY: "test-llm-key",
  CONTEXT_SIZE: "250000",
});
delete process.env.OPENHANDS_MODEL_DOWNLOADS_SUPPORTED;
const { handleModelManager } = await import("../../../services/openhands/model-manager.mjs");

const appServer = createServer((req, res) => {
  if (!handleModelManager(req, res, req.url.split("?", 1)[0])) res.writeHead(404).end();
});
const appPort = await listen(appServer);
const requestJson = async (path, options = {}) => {
  const response = await fetch(`http://127.0.0.1:${appPort}${path}`, {
    ...options,
    headers: {
      "X-Session-API-Key": "test-session-key",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
  });
  return { status: response.status, body: await response.json() };
};

after(async () => {
  await Promise.all([appServer, routerServer, modelServer].map((server) => new Promise((resolve) => {
    server.close(resolve);
    server.closeAllConnections?.();
  })));
  await rm(workspace, { recursive: true, force: true });
  for (const [key, value] of Object.entries(originalEnv)) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
});

test("only offers models present in the live OpenHands model router", async () => {
  const result = await requestJson("/local-models/catalog");
  assert.equal(result.status, 200);
  assert.equal(result.body.default_alias, "qwen4-35b-a3b-heretic");
  assert.equal(result.body.downloads_supported, true);
  const qwen4 = result.body.models.find((model) => model.alias === "qwen4-35b-a3b-heretic");
  const qwen3 = result.body.models.find((model) => model.alias === "qwen3-coder-30b-a3b");
  assert.equal(qwen4.quantizations.find((choice) => choice.quant === "Q4_K_M").routed, true);
  assert.equal(qwen4.quantizations.find((choice) => choice.quant === "IQ4_XS").routed, false);
  assert.equal(qwen3.quantizations.find((choice) => choice.quant === "Q3_K_M").downloaded, true);
  assert.equal(qwen3.quantizations.find((choice) => choice.quant === "Q3_K_M").routed, false);
});

test("turns backend 404 download failures into a recoverable message", async () => {
  const result = await requestJson("/local-models/download", {
    method: "POST",
    body: JSON.stringify({ alias: "qwen4-35b-a3b-heretic", quant: "Q4_K_M", context: 16384 }),
  });
  assert.equal(result.status, 409);
  assert.match(result.body.detail, /does not support on-demand model downloads/i);
  assert.equal(downloadCalls, 1);
});

test("blocks download requests cleanly when the active backend disables downloads", async () => {
  process.env.OPENHANDS_MODEL_DOWNLOADS_SUPPORTED = "false";
  const result = await requestJson("/local-models/download", {
    method: "POST",
    body: JSON.stringify({ alias: "qwen4-35b-a3b-heretic", quant: "IQ4_XS", context: 16384 }),
  });
  assert.equal(result.status, 409);
  assert.match(result.body.detail, /active backend does not support downloads/i);
  assert.equal(downloadCalls, 1);
});

test("rejects oversized model-download bodies and keeps the endpoint responsive", async () => {
  const result = await requestJson("/local-models/download", {
    method: "POST",
    body: JSON.stringify({ padding: "x".repeat(2000) }),
  });
  assert.equal(result.status, 413);
  assert.match(result.body.detail, /request body exceeds 1024 bytes/);
  assert.equal(downloadCalls, 1);

  const catalog = await requestJson("/local-models/catalog");
  assert.equal(catalog.status, 200);
  assert.equal(catalog.body.default_alias, "qwen4-35b-a3b-heretic");
});
