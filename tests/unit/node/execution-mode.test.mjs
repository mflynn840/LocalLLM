import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdtempSync, mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
const originalLocalBackendKey = process.env.LOCAL_BACKEND_API_KEY;
process.env.LOCAL_BACKEND_API_KEY = "test-session-key";
const { capQwenIterations, handleExecutionMode } = await import("../../../services/openhands/execution-mode.mjs");
const { normalizeModelContextSelection } = await import("../../../services/openhands/local-model-context.mjs");
if (originalLocalBackendKey === undefined) delete process.env.LOCAL_BACKEND_API_KEY;
else process.env.LOCAL_BACKEND_API_KEY = originalLocalBackendKey;

test("normalizes OpenHands input-token budgets back to selectable total context windows", () => {
  assert.equal(normalizeModelContextSelection("qwen4-35b-a3b-heretic", 245904), 250000);
  assert.equal(normalizeModelContextSelection("qwen4-35b-a3b-heretic", 195904), 200000);
  assert.equal(normalizeModelContextSelection("qwen4-35b-a3b-heretic", 245905), null);
});

test("caps Qwen conversation iterations and enables stuck detection", () => {
  const originalLimit = process.env.OPENHANDS_QWEN_MAX_ITERATIONS;
  process.env.OPENHANDS_QWEN_MAX_ITERATIONS = "60";
  try {
    const overBudget = { max_iterations: 500 };
    capQwenIterations(overBudget, "qwen4-35b");
    assert.equal(overBudget.max_iterations, 60);
    assert.equal(overBudget.stuck_detection, true);

    const withinBudget = { max_iterations: 25 };
    capQwenIterations(withinBudget, "qwen4-35b");
    assert.equal(withinBudget.max_iterations, 25);
    assert.equal(withinBudget.stuck_detection, true);

    const otherModel = { max_iterations: 500 };
    capQwenIterations(otherModel, "llama-70b");
    assert.deepEqual(otherModel, { max_iterations: 500 });
  } finally {
    if (originalLimit === undefined) delete process.env.OPENHANDS_QWEN_MAX_ITERATIONS;
    else process.env.OPENHANDS_QWEN_MAX_ITERATIONS = originalLimit;
  }
});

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
          max_input_tokens: contextToReturn - 4096,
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
          pendingContext = Number(switched.model.match(/-ctx(\d+)$/)?.[1]);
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
  assert.equal(switched.max_input_tokens, 192512);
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
  assert.match((await overLimit.json()).detail, /unavailable.*250000/);
  assert.equal(switched.max_input_tokens, 192512);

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

test("serializes competing context updates and leaves the later selection active", async (t) => {
  const conversationId = "9f497895-c28e-4898-8d2b-123456789abc";
  let activeBackendRequests = 0;
  let maxActiveBackendRequests = 0;
  let readCount = 0;
  let signalFirstRead;
  const firstRead = new Promise((resolve) => { signalFirstRead = resolve; });
  let currentLlm = {
    model: "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx32768",
    max_input_tokens: 32768,
    api_key: "test-llm-key",
    base_url: "http://gateway.example/v1",
    capability_overrides: {},
  };
  const agentServer = createServer((req, res) => {
    activeBackendRequests += 1;
    maxActiveBackendRequests = Math.max(maxActiveBackendRequests, activeBackendRequests);
    const finish = (body) => setTimeout(() => {
      activeBackendRequests -= 1;
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify(body));
    }, 20);
    if (req.method === "GET") {
      assert.equal(req.url, `/api/conversations/${conversationId}`);
      readCount += 1;
      if (readCount === 1) signalFirstRead();
      finish({ agent: { llm: { ...currentLlm } } });
      return;
    }
    assert.equal(req.method, "POST");
    assert.equal(req.url, `/api/conversations/${conversationId}/switch_llm`);
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      currentLlm = JSON.parse(body).llm;
      finish({ success: true });
    });
  });
  const agentPort = await listen(agentServer);
  const appServer = createServer((req, res) => {
    if (!handleExecutionMode(req, res, `http://127.0.0.1:${agentPort}`)) res.writeHead(404).end();
  });
  const appPort = await listen(appServer);
  const originalEnv = Object.fromEntries([
    "LOCAL_BACKEND_API_KEY", "SESSION_API_KEY", "OPENHANDS_MODEL_CATALOG_PATH",
    "CONTEXT_SIZE", "OPENHANDS_MODEL_CONTEXT_MAX", "OPENHANDS_QWEN4_CONTEXT_MAX",
    "LLM_API_KEY", "LLM_BASE_URL",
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

  const update = (context) => fetch(`http://127.0.0.1:${appPort}/local-models/active-context`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Session-API-Key": "test-session-key" },
    body: JSON.stringify({ conversation_id: conversationId, context }),
  });
  const first = update(196608);
  await firstRead;
  const second = update(229376);
  const [firstResponse, secondResponse] = await Promise.all([first, second]);

  assert.equal(firstResponse.status, 200);
  assert.equal(secondResponse.status, 200);
  assert.equal(maxActiveBackendRequests, 1);
  assert.equal(currentLlm.max_input_tokens, 225280);
  assert.equal(currentLlm.model,
    "litellm_proxy/openhands-qwen4-35b-a3b-heretic-qQ4_K_M-ctx229376");
});

test("lists mounted workspaces and applies an active conversation workspace switch", async (t) => {
  const conversationId = "9f497895-c28e-4898-8d2b-123456789abc";
  const root = mkdtempSync(join(tmpdir(), "openhands-workspaces-"));
  const firstWorkspace = join(root, "local-project");
  const secondWorkspace = join(root, "dealership-simulator");
  const registeredWorkspace = join(firstWorkspace, "chosen-subfolder");
  const rejectedWorkspace = join(root, "unmounted");
  mkdirSync(firstWorkspace);
  mkdirSync(secondWorkspace);
  mkdirSync(registeredWorkspace);
  mkdirSync(rejectedWorkspace);
  let activeWorkspace = firstWorkspace;
  let switchCalls = 0;
  const agentServer = createServer((req, res) => {
    assert.equal(req.headers["x-session-api-key"], "test-session-key");
    if (req.method === "GET") {
      if (req.url === "/api/workspaces") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ workspaces: [{ path: registeredWorkspace, name: "Chosen Subfolder" }] }));
        return;
      }
      assert.equal(req.url, `/api/conversations/${conversationId}`);
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ workspace: { working_dir: activeWorkspace } }));
      return;
    }
    assert.equal(req.method, "POST");
    assert.equal(req.url, `/api/conversations/${conversationId}/switch_workspace`);
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => { body += chunk; });
    req.on("end", () => {
      activeWorkspace = JSON.parse(body).working_dir;
      switchCalls += 1;
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ success: true, working_dir: activeWorkspace }));
    });
  });
  const agentPort = await listen(agentServer);
  const appServer = createServer((req, res) => {
    if (!handleExecutionMode(req, res, `http://127.0.0.1:${agentPort}`)) res.writeHead(404).end();
  });
  const appPort = await listen(appServer);
  const keys = [
    "LOCAL_BACKEND_API_KEY", "SESSION_API_KEY", "OPENHANDS_HOST_WORKSPACE_PATH",
    "OPENHANDS_WORKSPACE_PATH", "OPENHANDS_UNITY_PROJECT_PATH",
  ];
  const originalEnv = Object.fromEntries(keys.map((key) => [key, process.env[key]]));
  Object.assign(process.env, {
    LOCAL_BACKEND_API_KEY: "test-session-key",
    OPENHANDS_HOST_WORKSPACE_PATH: firstWorkspace,
    OPENHANDS_WORKSPACE_PATH: firstWorkspace,
    OPENHANDS_UNITY_PROJECT_PATH: secondWorkspace,
  });
  t.after(async () => {
    for (const [key, value] of Object.entries(originalEnv)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    rmSync(root, { recursive: true, force: true });
    await Promise.all([close(appServer), close(agentServer)]);
  });

  const choices = await fetch(`http://127.0.0.1:${appPort}/canvas/local-models/workspaces`);
  assert.equal(choices.status, 200);
  assert.deepEqual((await choices.json()).workspaces, [
    { path: firstWorkspace, label: "local-project" },
    { path: secondWorkspace, label: "Unity dealership simulator" },
    { path: registeredWorkspace, label: "Chosen Subfolder" },
  ]);

  const update = (working_dir) => fetch(`http://127.0.0.1:${appPort}/canvas/local-models/active-workspace`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Session-API-Key": "test-session-key" },
    body: JSON.stringify({ conversation_id: conversationId, working_dir }),
  });
  const applied = await update(secondWorkspace);
  assert.equal(applied.status, 200, JSON.stringify(await applied.clone().json()));
  assert.deepEqual(await applied.json(), { applied: true, working_dir: secondWorkspace });
  assert.equal(activeWorkspace, secondWorkspace);
  assert.equal(switchCalls, 1);

  const registeredApplied = await update(registeredWorkspace);
  assert.equal(registeredApplied.status, 200, JSON.stringify(await registeredApplied.clone().json()));
  assert.deepEqual(await registeredApplied.json(), { applied: true, working_dir: registeredWorkspace });
  assert.equal(activeWorkspace, registeredWorkspace);
  assert.equal(switchCalls, 2);

  const rejected = await update(rejectedWorkspace);
  assert.equal(rejected.status, 400);
  assert.match((await rejected.json()).detail, /configured, mounted workspace/);
  assert.equal(switchCalls, 2);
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
