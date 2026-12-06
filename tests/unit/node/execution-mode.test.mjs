import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
const originalLocalBackendKey = process.env.LOCAL_BACKEND_API_KEY;
process.env.LOCAL_BACKEND_API_KEY = "test-session-key";
const { handleExecutionMode } = await import("../../../services/openhands/execution-mode.mjs");
if (originalLocalBackendKey === undefined) delete process.env.LOCAL_BACKEND_API_KEY;
else process.env.LOCAL_BACKEND_API_KEY = originalLocalBackendKey;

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

test("applies a selected context size to the current local-model conversation", async (t) => {
  const conversationId = "9f497895-c28e-4898-8d2b-123456789abc";
  let switched;
  let effectiveContext = 81920;
  let rejectContextUpdate = false;
  let pendingContext;
  let staleReadbacks = 0;
  const agentServer = createServer((req, res) => {
    assert.equal(req.headers["x-session-api-key"], "test-session-key");
    if (req.method === "GET") {
      assert.equal(req.url, `/api/conversations/${conversationId}`);
      const contextToReturn = effectiveContext;
      if (pendingContext && staleReadbacks > 0) {
        staleReadbacks -= 1;
        if (staleReadbacks === 0) effectiveContext = pendingContext;
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({
        agent: { llm: {
          model: `litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx${contextToReturn}`,
          api_key: null,
          base_url: "http://old.example/v1",
          max_input_tokens: contextToReturn,
          capability_overrides: {},
        } },
      }));
      return;
    }
    assert.equal(req.method, "POST");
    assert.equal(req.url, `/api/conversations/${conversationId}/switch_llm`);
    let text = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { text += chunk; });
    req.on("end", () => {
      switched = JSON.parse(text).llm;
        if (!rejectContextUpdate) {
          pendingContext = switched.max_input_tokens;
          staleReadbacks = 2;
        }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ success: true }));
    });
  });
  const agentPort = await listen(agentServer);
  const appServer = createServer((req, res) => {
    if (!handleExecutionMode(req, res, `http://127.0.0.1:${agentPort}`)) {
      res.writeHead(404).end();
    }
  });
  const appPort = await listen(appServer);
  const originalEnv = Object.fromEntries([
    "LOCAL_BACKEND_API_KEY", "SESSION_API_KEY", "OPENHANDS_MODEL_CATALOG_PATH",
    "CONTEXT_SIZE", "OPENHANDS_MODEL_CONTEXT_MAX", "OPENHANDS_QWEN4_CONTEXT_MAX", "LLM_API_KEY", "LLM_BASE_URL",
  ].map((key) => [key, process.env[key]]));
  Object.assign(process.env, {
    LOCAL_BACKEND_API_KEY: "test-session-key",
    OPENHANDS_MODEL_CATALOG_PATH: "config/models.tsv",
    CONTEXT_SIZE: "1000000",
    OPENHANDS_MODEL_CONTEXT_MAX: "1000000",
    OPENHANDS_QWEN4_CONTEXT_MAX: "250000",
    LLM_API_KEY: "test-llm-key",
    LLM_BASE_URL: "http://gateway.example/v1",
  });
  t.after(async () => {
    for (const [key, value] of Object.entries(originalEnv)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    await Promise.all([close(appServer), close(agentServer)]);
  });

  const response = await fetch(`http://127.0.0.1:${appPort}/canvas/local-models/active-context`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-API-Key": "test-session-key",
    },
    body: JSON.stringify({ conversation_id: conversationId, context: 196608 }),
  });
  const result = await response.json();

  assert.equal(response.status, 200);
  assert.deepEqual(result, {
    applied: true,
    model: "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx196608",
    context: 196608,
  });
  assert.equal(switched.max_input_tokens, 196608);
  assert.equal(switched.api_key, "test-llm-key");
  assert.equal(switched.base_url, "http://gateway.example/v1");
  assert.equal(switched.capability_overrides.supports_vision, true);

  const overLimit = await fetch(`http://127.0.0.1:${appPort}/canvas/local-models/active-context`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-API-Key": "test-session-key",
    },
    body: JSON.stringify({ conversation_id: conversationId, context: 300000 }),
  });
  assert.equal(overLimit.status, 400);
  assert.match((await overLimit.json()).detail, /not available for this LocalLLM model/);
  assert.equal(switched.max_input_tokens, 196608);

  rejectContextUpdate = true;
  const mismatch = await fetch(`http://127.0.0.1:${appPort}/canvas/local-models/active-context`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-API-Key": "test-session-key",
    },
    body: JSON.stringify({ conversation_id: conversationId, context: 229376 }),
  });
  assert.equal(mismatch.status, 502);
  assert.match((await mismatch.json()).detail, /did not report it as active/);
});

test("applies the selected model context to inline summarizing-condenser policy", async (t) => {
  let forwarded;
  const agentServer = createServer((req, res) => {
    assert.equal(req.method, "POST");
    assert.equal(req.url, "/api/conversations");
    let text = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { text += chunk; });
    req.on("end", () => {
      forwarded = JSON.parse(text);
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ conversation_id: "9f497895-c28e-4898-8d2b-123456789abc" }));
    });
  });
  const agentPort = await listen(agentServer);
  const appServer = createServer((req, res) => {
    if (!handleExecutionMode(req, res, `http://127.0.0.1:${agentPort}`)) res.writeHead(404).end();
  });
  const appPort = await listen(appServer);
  const originalEnv = Object.fromEntries([
    "OPENHANDS_MODEL_CATALOG_PATH", "CONTEXT_SIZE", "OPENHANDS_MODEL_CONTEXT_MAX",
    "OPENHANDS_QWEN4_CONTEXT_MAX", "LLM_API_KEY", "LLM_BASE_URL",
  ].map((key) => [key, process.env[key]]));
  Object.assign(process.env, {
    OPENHANDS_MODEL_CATALOG_PATH: "config/models.tsv",
    CONTEXT_SIZE: "1000000",
    OPENHANDS_MODEL_CONTEXT_MAX: "1000000",
    OPENHANDS_QWEN4_CONTEXT_MAX: "250000",
    LLM_API_KEY: "test-llm-key",
    LLM_BASE_URL: "http://gateway.example/v1",
  });
  t.after(async () => {
    for (const [key, value] of Object.entries(originalEnv)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    await Promise.all([close(appServer), close(agentServer)]);
  });

  const response = await fetch(`http://127.0.0.1:${appPort}/api/conversations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Cookie: "openhands_terminal=docker; openhands_model=qwen4-35b-a3b-heretic; openhands_quant=Q4_K_M; openhands_context=250000; openhands_effort=high",
    },
    body: JSON.stringify({ agent_settings: {
      llm: { model: "local-model", capability_overrides: {} },
      condenser: { condenser_kind: "llm_summarizing", max_tokens: null },
    } }),
  });

  assert.equal(response.status, 200);
  assert.equal(forwarded.agent_settings.llm.model,
    "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx250000");
  assert.equal(forwarded.agent_settings.llm.max_input_tokens, 250000);
  assert.equal(forwarded.agent_settings.llm.reasoning_effort, "high");
  assert.equal(forwarded.agent_settings.condenser.max_tokens, 200000);
  assert.equal("llm" in forwarded.agent_settings.condenser, false);
});
