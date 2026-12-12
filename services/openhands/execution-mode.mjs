import { request } from "node:http";
import { createConnection } from "node:net";
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import { basename, isAbsolute, relative, resolve, sep } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { handleModelManager } from "./model-manager.mjs";
import { modelContextSteps, normalizeModelContextSelection } from "./local-model-context.mjs";

const socketPath = "/run/openhands-host/terminal.sock";
const cookie = "openhands_terminal";
const maxBody = 8 * 1024 * 1024;
const reasoningEfforts = new Set(["none", "minimal", "low", "medium", "high", "xhigh", "max"]);

function responds() {
  return new Promise((resolve) => {
    if (process.env.OPENHANDS_HOST_TERMINAL_ENABLED !== "true" ||
        process.env.OPENHANDS_ALLOW_COMMANDS !== "true") {
      resolve(false);
      return;
    }
    const connection = createConnection(socketPath);
    const finish = (available) => {
      connection.destroy();
      resolve(available);
    };
    connection.once("connect", () => finish(true));
    connection.once("error", () => finish(false));
    connection.setTimeout(500, () => finish(false));
  });
}

function json(res, status, data) {
  res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  res.end(JSON.stringify(data));
}

function isHostCookie(req) {
  const selected = (req.headers.cookie ?? "").split(";").map((value) => value.trim())
    .find((value) => value.startsWith(`${cookie}=`));
  // The owner Canvas edits files as the WSL user by default. Docker remains an
  // explicit opt-in for isolated project-only work.
  return !selected || selected === `${cookie}=wsl`;
}

function cookieValue(req, name) {
  const value = (req.headers.cookie ?? "").split(";").map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1);
  if (!value) return "";
  try { return decodeURIComponent(value); } catch { return ""; }
}

function configuredWorkspaces() {
  const roots = [
    ["Workspace", process.env.OPENHANDS_HOST_WORKSPACE_PATH || process.env.OPENHANDS_WORKSPACE_PATH],
    ["Unity dealership simulator", process.env.OPENHANDS_UNITY_PROJECT_PATH],
  ];
  const seen = new Set();
  return roots.flatMap(([label, rawPath]) => {
    if (typeof rawPath !== "string" || !isAbsolute(rawPath)) return [];
    let path;
    try {
      path = realpathSync(resolve(rawPath));
      if (!existsSync(path) || !statSync(path).isDirectory()) return [];
    } catch { return []; }
    if (seen.has(path)) return [];
    seen.add(path);
    const name = basename(path) || path;
    return [{ path, label: label === "Workspace" ? name : label }];
  });
}

function isWithinWorkspaceRoot(root, candidate) {
  const pathFromRoot = relative(root, candidate);
  return pathFromRoot === "" || (!isAbsolute(pathFromRoot) && pathFromRoot !== ".." && !pathFromRoot.startsWith(`..${sep}`));
}

async function availableWorkspaces(backend, sessionApiKey) {
  const roots = configuredWorkspaces();
  if (!sessionApiKey) return roots;
  let saved;
  try {
    saved = await requestBackendJson(backend, "/api/workspaces", "GET", undefined, sessionApiKey);
  } catch {
    return roots;
  }
  const result = [...roots];
  const seen = new Set(result.map((workspace) => workspace.path));
  for (const workspace of Array.isArray(saved?.workspaces) ? saved.workspaces : []) {
    if (typeof workspace?.path !== "string" || !isAbsolute(workspace.path)) continue;
    try {
      const path = realpathSync(resolve(workspace.path));
      if (seen.has(path) || !roots.some((root) => isWithinWorkspaceRoot(root.path, path)) ||
          !existsSync(path) || !statSync(path).isDirectory()) continue;
      seen.add(path);
      result.push({ path, label: typeof workspace.name === "string" && workspace.name ? workspace.name : basename(path) });
    } catch { /* Ignore missing, inaccessible, or out-of-mount saved folders. */ }
  }
  return result;
}

function launchSettings(payload) {
  if (payload.agent_settings && typeof payload.agent_settings === "object") return payload.agent_settings;
  if (payload.agent && typeof payload.agent === "object") return payload.agent;
  return null;
}

function usesAgentProfile(payload) {
  return typeof payload.agent_profile_id === "string" && payload.agent_profile_id.length > 0;
}

function appendGuidance(settings, guidance) {
  settings.agent_context ||= {};
  const suffix = settings.agent_context.system_message_suffix || "";
  if (!suffix.includes(guidance)) {
    settings.agent_context.system_message_suffix = [suffix, guidance].filter(Boolean).join("\n\n");
  }
}

function initialMessageText(payload) {
  const content = payload?.initial_message?.content;
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content.map((part) => typeof part === "string" ? part : (part?.text || "")).join("\n");
}

function wslWorkspace(requested) {
  const configuredHostRoot = process.env.OPENHANDS_HOST_WORKSPACE_PATH || process.env.OPENHANDS_WORKSPACE_PATH || "/projects";
  const hostRoot = resolve(isAbsolute(configuredHostRoot) ? configuredHostRoot : "/projects");
  const containerRootValue = process.env.OPENHANDS_WORKSPACE_PATH || "/projects";
  const containerRoot = resolve(isAbsolute(containerRootValue) ? containerRootValue : "/projects");
  if (typeof requested !== "string" || !isAbsolute(requested)) return hostRoot;

  const candidate = resolve(requested);
  const isWithin = (root, value) => {
    const pathFromRoot = relative(root, value);
    return pathFromRoot === "" || (!isAbsolute(pathFromRoot) && pathFromRoot !== ".." && !pathFromRoot.startsWith(`..${sep}`));
  };
  if (isWithin(containerRoot, candidate)) return resolve(hostRoot, relative(containerRoot, candidate));
  if (isWithin(hostRoot, candidate)) return candidate;
  // OpenHands creates a private container-only directory when the UI has no
  // workspace selected. A WSL conversation must use the mounted owner workspace.
  if (candidate === "/home/openhands" || candidate.startsWith("/home/openhands/")) return hostRoot;
  return candidate;
}

function inferredSshHost(payload) {
  const text = initialMessageText(payload).toLowerCase();
  return /\bjetson\b/.test(text) ? "jetson" : "";
}

export function applyUnlimitedIterations(payload, modelAlias) {
  // The API requires a positive integer, so use JavaScript's largest exact
  // integer as an effectively unlimited run budget. The server-side SDK
  // applies the same value when resuming older conversations created with a
  // lower max_iterations setting.
  payload.max_iterations = Number.MAX_SAFE_INTEGER;
  if (typeof modelAlias === "string" && modelAlias.toLowerCase().includes("qwen")) {
    payload.stuck_detection = true;
  }
}

// Keep the old export for integrations that imported it before the cap was removed.
export const capQwenIterations = applyUnlimitedIterations;

function applySshRoute(payload, host) {
  if (!host) return;
  const settings = launchSettings(payload);
  // Profile launches are narrowed after profile resolution by local_execution.py.
  if (!settings && usesAgentProfile(payload)) return;
  if (!settings) throw new Error("SSH routing requires an OpenHands settings profile.");
  const ssh = settings.mcp_config?.["ssh-hosts"];
  if (!ssh) throw new Error("The ssh-hosts MCP is not configured for this profile.");
  settings.mcp_config = { "ssh-hosts": ssh };
  settings.tools = (settings.tools || []).filter((tool) =>
    ["task_tracker", "TaskTrackerTool"].includes(tool?.name));
  appendGuidance(settings,
    `<ssh-task-route>\nThis conversation is pinned to SSH host key ${host}. ` +
    "Use only ssh-hosts MCP tools for discovery, file mapping, search, reads, writes, commands, and verification. " +
    "Start with ssh_hosts and ssh_map_files. Do not inspect or modify the local workspace and do not use terminal, " +
    "local file editing, or local repository tools. All paths mentioned by the user are paths on the SSH host. " +
    "The saved host key selects the connection; use ssh_exec with hostname when the actual system hostname is requested.\n" +
    "</ssh-task-route>");
}

function applyWslTerminal(payload) {
  const settings = launchSettings(payload);
  // The Canvas UI normally sends the selected agent profile by ID. OpenHands
  // resolves that profile after this ingress forwards the request, and the
  // local_execution hook applies the WSL terminal to the resolved settings.
  if (!settings && usesAgentProfile(payload)) return;
  if (!settings) throw new Error("My PC (WSL) mode requires an OpenHands settings profile.");
  let tools = settings.tools;
  if (!Array.isArray(tools) || tools.length === 0) {
    tools = [
      { name: "terminal", params: {} },
      { name: "file_editor", params: {} },
      { name: "task_tracker", params: {} },
      { name: "switch_llm", params: {} },
    ];
  }
  const terminal = tools.find((tool) => ["terminal", "TerminalTool"].includes(tool?.name));
  if (!terminal) throw new Error("The selected OpenHands profile has no terminal tool for My PC (WSL) mode.");
  terminal.params = {
    ...(terminal.params || {}),
    terminal_type: "subprocess",
    shell_path: "/usr/local/bin/openhands-host-terminal",
    max_observation_wait_seconds: 45,
    env: {
      ...(terminal.params?.env || {}),
      NO_COLOR: "1",
      FORCE_COLOR: "0",
      PAGER: "cat",
      GIT_PAGER: "cat",
      TERM: "dumb",
      COLUMNS: "120",
      LINES: "40",
      CLICOLOR: "0",
      CLICOLOR_FORCE: "0",
      LS_COLORS: "",
    },
  };
  // WSL conversations execute on the owner host, while delegated children
  // inherit the container workspace. Remove the task tool from this schema.
  settings.tools = tools.filter((tool) =>
    !["task_tool_set", "TaskToolSet"].includes(tool?.name));
  // LiteLLM's OpenHands provider appends `/v1/...` to base_url itself. The
  // saved profile is shared with OpenAI clients and therefore includes `/v1`;
  // remove that suffix for this SDK provider to avoid `/v1/v1/model/info`.
  if (settings.llm?.base_url) settings.llm.base_url = settings.llm.base_url.replace(/\/v1\/?$/, "");
  appendGuidance(settings,
    "My PC (WSL) mode is active for this conversation. The terminal runs as the WSL user in the host distribution. " +
    "Use the host terminal for host-only filesystem access, Unity CLI operations, and shell diagnostics. " +
    "For Unity project work, use Unity MCP script and scene tools whenever mcpforunity://editor/state reports a ready Editor. " +
    "Do not write C# source with printf or echo. Use create_script or script_apply_edits, wait for compilation, and inspect the Console; " +
    "do not call refresh_unity after those tools just to trigger import. Use terminal writes only when the Editor is unavailable or Unity MCP cannot reach the project; " +
    "write one file per call with a quoted heredoc or structured file writer and read the saved file back. " +
    "Set timeout=45 seconds for short terminal commands; after a timeout, interrupt once and inspect the result instead of repeating the command. " +
    "Use Docker-mounted file tools only when Docker mode is explicitly selected. " +
    "For a requested SSH task, use only ssh-hosts MCP tools for inspection, file edits, commands, and verification; " +
    "stay on that SSH host until the task is complete.");
}

function applyModelSelection(payload, alias, quant, context, effort) {
  if (process.env.OPENHANDS_REMOTE_MODEL_BACKEND === "true") {
    for (const tag of ["localmodel", "localquant", "localchildmodel", "localchildquant"]) {
      delete payload.tags[tag];
    }
    const settings = launchSettings(payload);
    if (settings?.llm) {
      settings.llm.model = process.env.OPENHANDS_DEFAULT_MODEL_ID || "litellm_proxy/local-model";
      if (process.env.LLM_BASE_URL) {
        settings.llm.base_url = process.env.LLM_BASE_URL.replace(/\/v1\/?$/, "");
      }
    }
    return;
  }
  if (!alias) return;
  const settings = launchSettings(payload);
  // Profile launches are resolved inside OpenHands. Its local_execution hook
  // applies the selected model after resolution, matching the terminal path.
  if (!settings && usesAgentProfile(payload)) return;
  if (!settings?.llm) throw new Error("The selected OpenHands profile has no configurable local model settings.");
  if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(alias)) throw new Error("Invalid local model selection.");
  const catalogPath = process.env.OPENHANDS_MODEL_CATALOG_PATH || "/opt/local-models/models.tsv";
  let catalog;
  try {
    catalog = new Map(readFileSync(catalogPath, "utf8").split(/\r?\n/)
      .filter((line) => line && !line.startsWith("#")).map((line) => {
        const fields = line.split("|");
        return [fields[0], { defaultQuant: fields[4], quants: fields[5] ? fields[5].split(",") : [fields[4]] }];
      }));
  } catch (error) {
    throw new Error(`Could not read the local model catalog: ${error.message}`);
  }
  const entry = catalog.get(alias);
  if (!entry) throw new Error("The selected model is not in the LocalLLM catalog.");
  quant ||= entry.defaultQuant;
  if (!entry.quants.includes(quant)) throw new Error("The selected quantization is not available for this model.");
  const childAlias = payload.tags.localchildmodel || "";
  const childQuant = payload.tags.localchildquant || "";
  if (childAlias || childQuant) {
    const childEntry = catalog.get(childAlias);
    if (!childEntry || !childEntry.quants.includes(childQuant)) {
      throw new Error("The selected child model or quantization is not available in the LocalLLM catalog.");
    }
    const singleModelQueue = (process.env.OPENHANDS_MODEL_QUEUE_SINGLE_MODEL || "true").toLowerCase() !== "false";
    const activeAlias = process.env.MODEL_QUEUE_BACKEND_ALIAS || process.env.OPENHANDS_DEFAULT_MODEL_ALIAS || alias;
    const activeQuant = process.env.MODEL_QUEUE_BACKEND_QUANT || quant;
    if (singleModelQueue && (childAlias !== activeAlias || childQuant !== activeQuant)) {
      throw new Error("The active backend serves one model. Select the same child model or use a multi-model backend.");
    }
    settings.llm.extra_headers = {
      ...(settings.llm.extra_headers || {}),
      "X-OpenHands-Subagent-Model": `${childAlias}|${childQuant}`,
    };
  }
  const size = normalizeModelContextSelection(alias, context);
  if (size === null) {
    const maximum = Math.max(...modelContextSteps(alias));
    throw new Error(
      `Selected context ${context} is unavailable for ${alias}; supported windows range up to ${maximum}. ` +
      "Pass the total model context window, not its input-token budget.",
    );
  }
  settings.llm.model = `litellm_proxy/openhands-${alias}-q${quant}-ctx${size}`;
  if (process.env.LLM_BASE_URL) settings.llm.base_url = process.env.LLM_BASE_URL.replace(/\/v1\/?$/, "");
  settings.llm.max_input_tokens = size;
  settings.llm.timeout = Math.max(500, Number.parseInt(process.env.OPENHANDS_LLM_TIMEOUT || "500", 10));
  settings.llm.stream_idle_timeout = settings.llm.timeout;
  if (alias === "qwen4-35b-a3b-heretic") {
    settings.llm.capability_overrides = {
      ...(settings.llm.capability_overrides || {}),
      supports_vision: true,
    };
  }
  if (effort && reasoningEfforts.has(effort)) {
    settings.llm.reasoning_effort = effort;
    settings.llm.capability_overrides = {
      ...(settings.llm.capability_overrides || {}),
      supports_reasoning_effort: true,
    };
  }
  if (settings.condenser?.condenser_kind === "llm_summarizing") {
    // The condenser LLM is constructed from the selected agent LLM by the SDK;
    // only the summarizer policy (its trigger threshold) lives in launch settings.
    settings.condenser = {
      ...settings.condenser,
      max_tokens: Math.floor(size * 0.8),
    };
  }
}

async function launchConversation(req, res, backend) {
  const hostMode = isHostCookie(req);
  if (hostMode && !await responds()) {
    json(res, 503, { detail: "WSL terminal is unavailable. Select Docker or restart the local stack." });
    return;
  }

  let payload;
  try {
    const chunks = [];
    let bytes = 0;
    for await (const chunk of req) {
      bytes += chunk.length;
      if (bytes > maxBody) {
        json(res, 413, { detail: "Conversation request is too large." });
        return;
      }
      chunks.push(chunk);
    }
    payload = JSON.parse(Buffer.concat(chunks));
    if (!payload || Array.isArray(payload) || typeof payload !== "object") throw new Error();
  } catch {
    json(res, 400, { detail: "Invalid conversation request." });
    return;
  }
  payload.tags = { ...payload.tags };
  delete payload.tags.localfsaccess;
  if (cookieValue(req, "openhands_workspace_access") === "home") {
    payload.tags.localfsaccess = "home";
  }
  const selectedWorkspace = cookieValue(req, "openhands_workspace");
  const sessionApiKey = process.env.LOCAL_BACKEND_API_KEY || process.env.SESSION_API_KEY || "";
  const savedWorkspace = selectedWorkspace && (
    configuredWorkspaces().some((workspace) => workspace.path === selectedWorkspace) ||
    (await availableWorkspaces(backend, sessionApiKey)).some((workspace) => workspace.path === resolve(selectedWorkspace))
  );
  if (savedWorkspace) {
    const workspace = payload.workspace && typeof payload.workspace === "object" && !Array.isArray(payload.workspace)
      ? payload.workspace
      : {};
    payload.workspace = { ...workspace, working_dir: selectedWorkspace };
  }
  const sshHost = inferredSshHost(payload);
  if (sshHost) payload.tags.sshhost = sshHost;
  if (hostMode) {
    payload.tags.localterminal = "wsl";
    // A host shell cannot run in a per-conversation Docker worktree. Keep the
    // user's selected checkout and route this conversation through the local
    // agent process where the private WSL bridge is mounted.
    payload.worktree = false;
    payload.worktree_options = null;
    payload.conversation_runtime = "local";
    const workspace = payload.workspace && typeof payload.workspace === "object" && !Array.isArray(payload.workspace)
      ? payload.workspace
      : {};
    payload.workspace = {
      ...workspace,
      working_dir: wslWorkspace(workspace.working_dir),
    };
  }
  const model = cookieValue(req, "openhands_model");
  const quant = cookieValue(req, "openhands_quant");
  const context = cookieValue(req, "openhands_context");
  const effort = cookieValue(req, "openhands_effort");
  const childModel = cookieValue(req, "openhands_child_model");
  const childQuant = cookieValue(req, "openhands_child_quant");
  if (/^[a-zA-Z0-9._-]+$/.test(model)) payload.tags.localmodel = model;
  if (/^[a-zA-Z0-9._-]+$/.test(quant)) payload.tags.localquant = quant;
  if (/^\d{1,6}$/.test(context)) payload.tags.localcontext = context;
  if (reasoningEfforts.has(effort)) payload.tags.localeffort = effort;
  delete payload.tags.localchildmodel;
  delete payload.tags.localchildquant;
  const selectedChildModel = childModel || model;
  const selectedChildQuant = childModel ? childQuant : quant;
  if (/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(selectedChildModel)
      && /^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(selectedChildQuant)) {
    payload.tags.localchildmodel = selectedChildModel;
    payload.tags.localchildquant = selectedChildQuant;
  }
  applyUnlimitedIterations(
    payload,
    process.env.OPENHANDS_REMOTE_MODEL_BACKEND === "true"
      ? ""
      : payload.tags.localmodel || model || process.env.OPENHANDS_DEFAULT_MODEL_ALIAS || "",
  );
  try {
    if (hostMode) applyWslTerminal(payload);
    applySshRoute(payload, sshHost);
    if (model) applyModelSelection(payload, model, quant, context, effort);
  } catch (error) {
    json(res, 400, { detail: error.message });
    return;
  }

  const body = Buffer.from(JSON.stringify(payload));
  const headers = { ...req.headers, "content-length": body.length };
  delete headers["transfer-encoding"];
  const upstream = request(new URL("/api/conversations", backend), { method: "POST", headers }, (response) => {
    res.writeHead(response.statusCode, response.headers);
    response.pipe(res);
  });
  upstream.once("error", () => {
    if (!res.headersSent) json(res, 502, { detail: "Could not reach the Canvas agent server." });
    else res.destroy();
  });
  res.once("close", () => upstream.destroy());
  upstream.end(body);
}

function readJsonRequest(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let bytes = 0;
    req.on("data", (chunk) => {
      bytes += chunk.length;
      if (bytes > 16 * 1024) {
        reject(Object.assign(new Error("Request is too large."), { statusCode: 413 }));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => {
      try { resolve(JSON.parse(Buffer.concat(chunks).toString("utf8"))); }
      catch { reject(Object.assign(new Error("Invalid context update request."), { statusCode: 400 })); }
    });
    req.on("error", reject);
  });
}

function requestBackendJson(backend, path, method, payload, sessionApiKey) {
  return new Promise((resolve, reject) => {
    const body = payload === undefined ? null : Buffer.from(JSON.stringify(payload));
    const headers = { "X-Session-API-Key": sessionApiKey };
    if (body) {
      headers["Content-Type"] = "application/json";
      headers["Content-Length"] = body.length;
    }
    const upstream = request(new URL(path, backend), { method, headers }, (response) => {
      const chunks = [];
      response.on("data", (chunk) => chunks.push(chunk));
      response.on("end", () => {
        let result = {};
        try { result = JSON.parse(Buffer.concat(chunks).toString("utf8")); }
        catch { /* preserve a useful status when upstream returns non-JSON */ }
        if (response.statusCode < 200 || response.statusCode >= 300) {
          reject(Object.assign(
            new Error(result.detail || `Agent server request failed (${response.statusCode}).`),
            { statusCode: response.statusCode },
          ));
          return;
        }
        resolve(result);
      });
    });
    upstream.once("error", reject);
    upstream.end(body || undefined);
  });
}

function currentLocalVariant(model) {
  if (typeof model !== "string") return null;
  let rows;
  try {
    rows = readFileSync(process.env.OPENHANDS_MODEL_CATALOG_PATH || "/opt/local-models/models.tsv", "utf8")
      .split(/\r?\n/).filter((line) => line && !line.startsWith("#"));
  } catch { return null; }
  for (const row of rows) {
    const fields = row.split("|");
    const alias = fields[0];
    const quants = fields[5] ? fields[5].split(",") : [fields[4]];
    for (const quant of quants) {
      const prefix = `litellm_proxy/openhands-${alias}-q${quant}-ctx`;
      const size = model.startsWith(prefix) ? model.slice(prefix.length) : "";
      if (/^\d+$/.test(size)) return { alias, quant };
    }
  }
  return null;
}

let contextSwitchTail = Promise.resolve();

async function applyActiveContextUnlocked(req, res, backend) {
  const sessionApiKey = process.env.LOCAL_BACKEND_API_KEY || process.env.SESSION_API_KEY || "";
  if (!sessionApiKey || req.headers["x-session-api-key"] !== sessionApiKey) {
    json(res, 401, { detail: "A valid local session key is required." });
    return;
  }
  try {
    const payload = await readJsonRequest(req);
    const conversationId = payload?.conversation_id;
    if (typeof conversationId !== "string" ||
        !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(conversationId)) {
      throw Object.assign(new Error("A valid conversation ID is required."), { statusCode: 400 });
    }
    const size = Number(payload.context);
    const conversation = await requestBackendJson(
      backend, `/api/conversations/${conversationId}`, "GET", undefined, sessionApiKey,
    );
    const llm = conversation?.agent?.llm;
    const variant = currentLocalVariant(llm?.model);
    if (!llm || !variant) {
      throw Object.assign(new Error("This conversation is not using a selectable LocalLLM model."), { statusCode: 400 });
    }
    const normalizedSize = normalizeModelContextSelection(variant.alias, size);
    if (normalizedSize === null) {
      const maximum = Math.max(...modelContextSteps(variant.alias));
      throw Object.assign(new Error(
        `Selected context ${payload.context} is unavailable for ${variant.alias}; supported windows range up to ${maximum}. ` +
        "Pass the total model context window, not its input-token budget.",
      ), { statusCode: 400 });
    }
    llm.model = `litellm_proxy/openhands-${variant.alias}-q${variant.quant}-ctx${normalizedSize}`;
    const outputReserve = Math.max(1, Number.parseInt(process.env.OPENHANDS_OUTPUT_RESERVE_TOKENS || "4096", 10));
    llm.max_input_tokens = normalizedSize - Math.min(outputReserve, Math.floor(normalizedSize / 2));
    if (process.env.LLM_BASE_URL) llm.base_url = process.env.LLM_BASE_URL;
    if (process.env.LLM_API_KEY) llm.api_key = process.env.LLM_API_KEY;
    llm.timeout = Math.max(500, Number.parseInt(process.env.OPENHANDS_LLM_TIMEOUT || "500", 10));
    llm.stream_idle_timeout = llm.timeout;
    if (variant.alias === "qwen4-35b-a3b-heretic") {
      llm.capability_overrides = { ...(llm.capability_overrides || {}), supports_vision: true };
    }
    await requestBackendJson(
      backend, `/api/conversations/${conversationId}/switch_llm`, "POST", { llm }, sessionApiKey,
    );
    let appliedLlm;
    const expectedInputTokens = normalizedSize - Math.min(
      outputReserve,
      Math.floor(normalizedSize / 2),
    );
    for (const waitMs of [0, 100, 250, 500]) {
      if (waitMs) await delay(waitMs);
      const appliedConversation = await requestBackendJson(
        backend, `/api/conversations/${conversationId}`, "GET", undefined, sessionApiKey,
      );
      appliedLlm = appliedConversation?.agent?.llm;
      if (appliedLlm?.max_input_tokens === expectedInputTokens && appliedLlm?.model === llm.model) break;
    }
    if (appliedLlm?.max_input_tokens !== expectedInputTokens || appliedLlm?.model !== llm.model) {
      throw Object.assign(
        new Error("OpenHands accepted the context change but did not report it as active."),
        { statusCode: 502 },
      );
    }
    json(res, 200, { applied: true, model: llm.model, context: normalizedSize });
  } catch (error) {
    json(res, error.statusCode || 500, { detail: error.message || "Could not update the conversation context." });
  }
}

async function applyActiveWorkspaceUnlocked(req, res, backend) {
  const sessionApiKey = process.env.LOCAL_BACKEND_API_KEY || process.env.SESSION_API_KEY || "";
  if (!sessionApiKey || req.headers["x-session-api-key"] !== sessionApiKey) {
    json(res, 401, { detail: "A valid local session key is required." });
    return;
  }
  try {
    const payload = await readJsonRequest(req);
    const conversationId = payload?.conversation_id;
    if (typeof conversationId !== "string" ||
        !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(conversationId)) {
      throw Object.assign(new Error("A valid conversation ID is required."), { statusCode: 400 });
    }
    const workingDir = payload?.working_dir;
    const workspaces = await availableWorkspaces(backend, sessionApiKey);
    if (typeof workingDir !== "string" ||
        !workspaces.some((workspace) => workspace.path === resolve(workingDir))) {
      throw Object.assign(new Error("Choose a configured, mounted workspace."), { statusCode: 400 });
    }
    const path = `/api/conversations/${conversationId}/switch_workspace`;
    await requestBackendJson(backend, path, "POST", { working_dir: workingDir }, sessionApiKey);
    const conversation = await requestBackendJson(
      backend, `/api/conversations/${conversationId}`, "GET", undefined, sessionApiKey,
    );
    const applied = conversation?.workspace?.working_dir;
    if (applied !== workingDir) {
      throw Object.assign(new Error("OpenHands did not confirm the selected workspace as active."), { statusCode: 502 });
    }
    json(res, 200, { applied: true, working_dir: applied });
  } catch (error) {
    json(res, error.statusCode || 500, { detail: error.message || "Could not update the conversation workspace." });
  }
}

let workspaceSwitchTail = Promise.resolve();

function applyActiveWorkspace(req, res, backend) {
  const current = workspaceSwitchTail.then(() => applyActiveWorkspaceUnlocked(req, res, backend));
  workspaceSwitchTail = current.catch(() => {});
  return current;
}

function applyActiveContext(req, res, backend) {
  // Context changes are read-modify-switch-poll transactions. Serialize them
  // so simultaneous tabs cannot both derive a new model from stale state.
  const current = contextSwitchTail.then(() => applyActiveContextUnlocked(req, res, backend));
  contextSwitchTail = current.catch(() => {});
  return current;
}

export function handleExecutionMode(req, res, backend) {
  const path = (req.url ?? "/").split("?", 1)[0].replace(/^\/canvas(?=\/)/, "");
  if (req.method === "GET" && path === "/local-models/workspaces") {
    const agentBackend = backend || `http://127.0.0.1:${process.env.AGENT_SERVER_PORT || "18000"}`;
    const sessionApiKey = process.env.LOCAL_BACKEND_API_KEY || process.env.SESSION_API_KEY || "";
    availableWorkspaces(agentBackend, sessionApiKey).then((workspaces) => json(res, 200, { workspaces }));
    return true;
  }
  if (req.method === "POST" && path === "/local-models/active-workspace") {
    const agentBackend = backend || `http://127.0.0.1:${process.env.AGENT_SERVER_PORT || "18000"}`;
    applyActiveWorkspace(req, res, agentBackend);
    return true;
  }
  if (req.method === "POST" && path === "/local-models/active-context") {
    const agentBackend = backend || `http://127.0.0.1:${process.env.AGENT_SERVER_PORT || "18000"}`;
    applyActiveContext(req, res, agentBackend);
    return true;
  }
  if (handleModelManager(req, res, path)) return true;
  if (req.method === "GET" && path === "/local-execution/status") {
    responds().then((available) => json(res, 200, { available }));
    return true;
  }
  if (req.method === "POST" && path === "/api/conversations" && backend &&
      (isHostCookie(req) || cookieValue(req, "openhands_model") ||
       cookieValue(req, "openhands_workspace") || cookieValue(req, "openhands_workspace_access"))) {
    launchConversation(req, res, backend).catch(() => {
      if (!res.headersSent) json(res, 500, { detail: "Could not start the WSL terminal conversation." });
      else res.destroy();
    });
    return true;
  }
  return false;
}
