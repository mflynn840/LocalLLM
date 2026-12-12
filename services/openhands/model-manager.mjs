import { access, readFile, readdir } from "node:fs/promises";
import { request } from "node:http";
import { join } from "node:path";
import { URL } from "node:url";
import { modelContextLimit, modelContextSteps } from "./local-model-context.mjs";

const catalogPath = process.env.OPENHANDS_MODEL_CATALOG_PATH || "/opt/local-models/models.tsv";
const modelsRoot = process.env.OPENHANDS_MODELS_ROOT || "/models";
const serverUrl = process.env.OPENHANDS_MODEL_SERVER_URL || "http://llama-server:8080";
const llmBaseUrl = process.env.LLM_BASE_URL || "http://openhands-llm-gateway:4000/v1";
const modelServerApiKey = process.env.OPENHANDS_MODEL_SERVER_API_KEY || process.env.LLAMA_API_KEY || "";
const llmApiKey = process.env.LLM_API_KEY || "";
const sessionKey = process.env.LOCAL_BACKEND_API_KEY || "";
const preferredContext = Number.parseInt(process.env.OPENHANDS_DEFAULT_CONTEXT || "32768", 10);
const defaultAlias = process.env.OPENHANDS_DEFAULT_MODEL_ALIAS || "";
const remoteModelBackend = process.env.OPENHANDS_REMOTE_MODEL_BACKEND === "true";
const singleModelQueue = process.env.OPENHANDS_MODEL_QUEUE_SINGLE_MODEL !== "false";
const activeModelAlias = process.env.MODEL_QUEUE_BACKEND_ALIAS || defaultAlias;
const activeModelQuant = process.env.MODEL_QUEUE_BACKEND_QUANT || "";
const defaultContext = modelContextSteps(defaultAlias).includes(preferredContext)
  ? preferredContext
  : modelContextSteps(defaultAlias)[0];
const maxDownloadRequestBytes = 1024;
const downloadBodyTimeoutMs = 10_000;

function modelDownloadsSupported() {
  const configuredDownloadsSupported = process.env.OPENHANDS_MODEL_DOWNLOADS_SUPPORTED;
  if (configuredDownloadsSupported === "true") return true;
  if (configuredDownloadsSupported === "false") return false;
  try {
    return !/(?:^|[-.])(strata|basalt)(?:-server)?$/.test(new URL(serverUrl).hostname);
  } catch {
    return false;
  }
}

function modelServerAuthHeaders() {
  return modelServerApiKey ? { Authorization: `Bearer ${modelServerApiKey}` } : {};
}

function sendJson(res, status, payload) {
  res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  res.end(JSON.stringify(payload));
}

function authorized(req) {
  if (!sessionKey) return false;
  return req.headers["x-session-api-key"] === sessionKey;
}

function readDownloadBody(req) {
  return new Promise((resolve, reject) => {
    let settled = false;
    let byteCount = 0;
    const chunks = [];
    const timer = setTimeout(() => fail(408, "Model download request body timed out."), downloadBodyTimeoutMs);
    timer.unref?.();

    function cleanup() {
      clearTimeout(timer);
      req.removeListener("data", onData);
      req.removeListener("end", onEnd);
      req.removeListener("aborted", onAborted);
      req.removeListener("error", onError);
    }
    function fail(statusCode, message) {
      if (settled) return;
      settled = true;
      cleanup();
      req.pause();
      reject(Object.assign(new Error(message), { statusCode }));
    }
    function onData(chunk) {
      byteCount += chunk.length;
      if (byteCount > maxDownloadRequestBytes) {
        fail(413, `Model download request body exceeds ${maxDownloadRequestBytes} bytes.`);
        return;
      }
      chunks.push(chunk);
    }
    function onEnd() {
      if (settled) return;
      settled = true;
      cleanup();
      resolve(Buffer.concat(chunks).toString("utf8"));
    }
    function onAborted() { fail(400, "Model download request body was interrupted."); }
    function onError() { fail(400, "Could not read model download request body."); }

    const declared = Number(req.headers["content-length"] || 0);
    if (Number.isFinite(declared) && declared > maxDownloadRequestBytes) {
      fail(413, `Model download request body exceeds ${maxDownloadRequestBytes} bytes.`);
      return;
    }
    req.on("data", onData);
    req.once("end", onEnd);
    req.once("aborted", onAborted);
    req.once("error", onError);
  });
}

function jsonRequestAt(baseUrl, path, method = "GET", payload = undefined, apiKey = "") {
  return new Promise((resolve, reject) => {
    const body = payload === undefined ? null : Buffer.from(JSON.stringify(payload));
    const upstream = request(new URL(path, baseUrl), {
      method,
      headers: {
        ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : modelServerAuthHeaders()),
        ...(body ? { "Content-Type": "application/json", "Content-Length": body.length } : {}),
      },
    }, (response) => {
      const chunks = [];
      response.on("data", (chunk) => chunks.push(chunk));
      response.on("end", () => {
        const text = Buffer.concat(chunks).toString("utf8");
        let data;
        try { data = JSON.parse(text); } catch { data = { detail: text.slice(0, 1000) }; }
        resolve({ status: response.statusCode || 502, data });
      });
    });
    upstream.once("error", reject);
    if (body) upstream.end(body);
    else upstream.end();
  });
}

function jsonRequest(path, method = "GET", payload = undefined) {
  return jsonRequestAt(serverUrl, path, method, payload);
}

function routerRequest(path) {
  return jsonRequestAt(`${llmBaseUrl.replace(/\/+$/, "")}/`, path.replace(/^\/+/, ""), "GET", undefined, llmApiKey);
}

async function readCatalog() {
  const text = await readFile(catalogPath, "utf8");
  return text.split(/\r?\n/).filter((line) => line && !line.startsWith("#")).map((line) => {
    const [alias, label, repo, folder, quant, quantList = ""] = line.split("|");
    return { alias, label, repo, folder, quant, quantizations: quantList ? quantList.split(",") : [quant] };
  });
}

function quantVariantId(alias, quant, context) {
  return `openhands-${alias}-q${quant}-ctx${context}`;
}

async function listGgufFiles(directory, prefix = "") {
  const files = [];
  try {
    for (const item of await readdir(directory, { withFileTypes: true })) {
      const relative = join(prefix, item.name);
      if (item.isDirectory()) files.push(...await listGgufFiles(join(directory, item.name), relative));
      else if (item.isFile() && item.name.toLowerCase().endsWith(".gguf") && !item.name.startsWith("mmproj-")) files.push(relative);
    }
  } catch { /* model directory is absent */ }
  return files;
}

function fileMatchesQuant(file, quant) {
  const name = file.toLowerCase();
  const index = name.indexOf(quant.toLowerCase());
  if (index < 0) return false;
  return quant.toUpperCase().startsWith("UD-") || name.slice(Math.max(0, index - 3), index) !== "ud-";
}

async function listModels(res) {
  if (remoteModelBackend) {
    try {
      const router = await routerRequest("models");
      if (router.status >= 400) {
        throw new Error(router.data?.error?.message || `OpenHands LLM router returned ${router.status}`);
      }
      const routedIds = new Set((router.data?.data || []).map((row) => row?.id));
      if (!routedIds.has("local-model")) {
        throw new Error("The configured OpenRouter default route is missing from the OpenHands LLM router.");
      }
      const contextLimit = modelContextLimit("");
      sendJson(res, 200, {
        models: [],
        context_limit: contextLimit,
        contexts: modelContextSteps(""),
        default_context: defaultContext,
        default_alias: defaultAlias,
        active_model_alias: null,
        active_model_quant: null,
        downloads_supported: false,
        remote_model: {
          alias: defaultAlias,
          label: `OpenRouter · ${defaultAlias}`,
        },
        reasoning_effort_levels: defaultAlias === "z-ai/glm-5.3" ? ["low", "high", "max"] : [],
        default_reasoning_effort: defaultAlias === "z-ai/glm-5.3" ? "max" : "default",
      });
      return;
    } catch (error) {
      sendJson(res, 503, { detail: `OpenRouter model route unavailable: ${error.message}` });
      return;
    }
  }
  try {
    const downloadsSupported = modelDownloadsSupported();
    const [catalog, server, router] = await Promise.all([
      readCatalog(), jsonRequest("/models"),
      routerRequest("models"),
    ]);
    if (server.status >= 400) throw new Error(server.data?.error?.message || `Model router returned ${server.status}`);
    if (router.status >= 400) throw new Error(router.data?.error?.message || `OpenHands LLM router returned ${router.status}`);
    const rows = server.data?.data || [];
    const routedIds = new Set((router.data?.data || []).map((row) => row?.id).filter((id) => typeof id === "string"));
    const models = await Promise.all(catalog.map(async (entry) => {
      const availableContexts = modelContextSteps(entry.alias);
      const modelDefaultContext = availableContexts.includes(preferredContext) ? preferredContext : availableContexts[0];
      const context = availableContexts.includes(modelDefaultContext) ? modelDefaultContext : availableContexts.at(-1);
      const files = await listGgufFiles(join(modelsRoot, entry.folder));
      const quantizations = await Promise.all(entry.quantizations.map(async (quant) => {
        const id = quantVariantId(entry.alias, quant, context);
        const serverModel = rows.find((row) => row.id === id);
        const statusValue = serverModel?.status?.value || "not_downloaded";
        let downloaded = ["loaded", "sleeping"].includes(statusValue)
          || files.some((name) => fileMatchesQuant(name, quant));
        if (!downloaded && serverModel?.path && !["incomplete", "downloading", "loading"].includes(statusValue)) {
          try { await access(serverModel.path); downloaded = true; } catch { /* missing HF cache */ }
        }
        return {
          quant, downloaded,
          routed: routedIds.has(id) && (!singleModelQueue || (
            entry.alias === activeModelAlias && (!activeModelQuant || quant === activeModelQuant)
          )),
          downloadable: downloadsSupported,
          status: downloaded && statusValue === "not_downloaded" ? "unloaded" : statusValue,
          progress: serverModel?.status?.progress || null,
          model_id: id,
        };
      }));
      const defaultQuant = quantizations.find((item) => item.quant === entry.quant) || quantizations[0];
      return {
        ...entry, quantizations,
        downloaded: defaultQuant?.downloaded || false,
        status: defaultQuant?.status || "not_downloaded",
        progress: defaultQuant?.progress || null,
        default_model_id: defaultQuant?.model_id || quantVariantId(entry.alias, entry.quant, context),
        default_context: context,
        context_limit: modelContextLimit(entry.alias),
      };
    }));
    sendJson(res, 200, {
      models,
      context_limit: modelContextLimit(""),
      contexts: modelContextSteps(""),
      default_context: defaultContext,
      default_alias: defaultAlias,
      active_model_alias: singleModelQueue ? activeModelAlias : null,
      active_model_quant: singleModelQueue ? activeModelQuant : null,
      downloads_supported: downloadsSupported,
    });
  } catch (error) {
    sendJson(res, 503, { detail: `Model router unavailable: ${error.message}` });
  }
}

function proxyEventStream(req, res) {
  const upstream = request(new URL("/models/sse", serverUrl), {
    method: "GET",
    headers: {
      ...modelServerAuthHeaders(),
      Accept: "text/event-stream",
      "Cache-Control": "no-cache",
    },
  }, (response) => {
    res.writeHead(response.statusCode || 502, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    });
    response.pipe(res);
  });
  upstream.once("error", () => {
    if (!res.headersSent) sendJson(res, 502, { detail: "Could not connect to model download progress." });
    else res.destroy();
  });
  res.once("close", () => upstream.destroy());
}

export function handleModelManager(req, res, path) {
  if (!path.startsWith("/local-models/")) return false;
  if (!authorized(req)) {
    sendJson(res, 401, { detail: "OpenHands session key required." });
    return true;
  }
  if (req.method === "GET" && path === "/local-models/catalog") {
    void listModels(res);
    return true;
  }
  if (req.method === "GET" && path === "/local-models/events") {
    proxyEventStream(req, res);
    return true;
  }
  if (req.method === "POST" && path === "/local-models/download") {
    void (async () => {
      try {
        const body = await readDownloadBody(req);
        if (!modelDownloadsSupported()) {
          sendJson(res, 409, { detail: "The active backend does not support downloads from this selector. Use setup.sh or start.sh to install and activate a supported model." });
          return;
        }
        const payload = JSON.parse(body || "{}");
        const catalog = await readCatalog();
        const entry = catalog.find((item) => item.alias === payload.alias);
        const quant = typeof payload.quant === "string" ? payload.quant : entry?.quant;
        const context = Number(payload.context);
        if (!entry || !entry.quantizations.includes(quant) || !Number.isInteger(context) ||
            !modelContextSteps(entry.alias).includes(context)) {
          sendJson(res, 400, { detail: "Unknown model or unsupported context size." });
          return;
        }
        const result = await jsonRequest("/models", "POST", {
          model: quantVariantId(entry.alias, quant, context),
        });
        if (result.status === 404 || result.status === 405) {
          sendJson(res, 409, { detail: "The active backend does not support on-demand model downloads. Install the model with setup.sh or select a backend with a model download API." });
          return;
        }
        if (result.status >= 400) {
          sendJson(res, result.status, {
            detail: result.data?.detail || result.data?.error?.message || `The backend rejected the model download request (${result.status}).`,
          });
          return;
        }
        sendJson(res, result.status, result.data);
      } catch (error) {
        if (res.headersSent) return;
        if (error.statusCode === 408 || error.statusCode === 413 || error.statusCode === 400) {
          res.setHeader("Connection", "close");
          sendJson(res, error.statusCode, { detail: error.message });
          res.once("finish", () => req.destroy());
          return;
        }
        sendJson(res, 502, { detail: `Could not start model download: ${error.message}` });
      }
    })();
    return true;
  }
  if (req.method === "GET" && path === "/local-models/properties") {
    const url = new URL(req.url || "/", "http://localhost");
    const model = url.searchParams.get("model") || "";
    if (!/^openhands-[a-zA-Z0-9._-]+(?:-q[a-zA-Z0-9._-]+)?-ctx\d+$/.test(model)) {
      sendJson(res, 400, { detail: "Invalid model selection." });
      return true;
    }
    Promise.all([
      jsonRequest(`/props?model=${encodeURIComponent(model)}`),
      jsonRequest(`/v1/models?model=${encodeURIComponent(model)}`),
    ]).then(async ([props, modelList]) => {
      const metadata = modelList.data?.data?.[0]?.meta || {};
      const templateCaps = props.data?.chat_template_caps || {};
      const capabilityEfforts = [
        templateCaps.reasoning_effort_levels,
        metadata.reasoning_effort_levels,
        metadata.chat_template_caps?.reasoning_effort_levels,
        props.data?.reasoning_effort_levels,
      ];
      const advertisedEfforts = capabilityEfforts.find((levels) => Array.isArray(levels) && levels.length) || [];
      const supportsXhigh = capabilityEfforts.some((levels) => Array.isArray(levels)
        && levels.some((level) => typeof level === "string" && level.trim().toLowerCase() === "xhigh"));
      const alias = (await readCatalog()).find((entry) => model.startsWith(`openhands-${entry.alias}-q`))?.alias || "";
      const isStrataQwen4 = /^qwen[-_.]?4(?:[-_.]|$)/i.test(alias)
        && new URL(serverUrl).hostname === "strata-server";
      const effortLevels = advertisedEfforts.length
        ? [...new Set([...advertisedEfforts, ...(isStrataQwen4 || supportsXhigh ? ["xhigh"] : [])])]
        : isStrataQwen4 ? ["low", "medium", "high", "xhigh"] : [];
      sendJson(res, 200, {
        context_train: metadata.n_ctx_train || props.data?.model_train_context || null,
        context_limit: modelContextLimit(alias),
        reasoning_effort_levels: effortLevels,
      });
    }).catch((error) => sendJson(res, 503, { detail: `Could not inspect model capabilities: ${error.message}` }));
    return true;
  }
  sendJson(res, 404, { detail: "Not found." });
  return true;
}
