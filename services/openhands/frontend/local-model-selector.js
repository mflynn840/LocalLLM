function initialModelChoice(models, { savedAlias, savedQuant, defaultAlias } = {}) {
  const available = (model, quant) => model?.quantizations?.find((choice) =>
    (quant === undefined || choice.quant === quant) && choice.downloaded && choice.routed);
  const savedModel = models.find((model) => model.alias === savedAlias);
  const defaultModel = models.find((model) => model.alias === defaultAlias);
  const choices = [
    savedModel && { model: savedModel, choice: available(savedModel, savedQuant) },
    defaultModel && { model: defaultModel, choice: available(defaultModel, defaultModel.quant) },
    ...models.map((model) => ({ model, choice: available(model, model.quant) })),
    ...models.map((model) => ({ model, choice: available(model) })),
  ];
  return choices.find((item) => item?.choice) || null;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { initialModelChoice };
} else (() => {
  const api = "/canvas/local-models";
  const picker = document.createElement("details");
  picker.className = "local-model-picker";
  picker.innerHTML = `
    <summary aria-label="Select spawner model for new conversations">Spawner: loading…</summary>
    <div class="local-model-menu">
      <div class="local-model-heading"><strong>Spawner model for new conversations</strong><button type="button" data-refresh aria-label="Refresh models">↻</button></div>
      <div class="local-model-list" role="list"></div>
      <p data-model-status role="status" aria-live="polite"></p>
      <p class="local-model-help">Only models enabled by the active backend can be selected. Downloading a model does not add a route until the stack starts with it.</p>
    </div>`;
  const childPicker = document.createElement("details");
  childPicker.className = "local-child-model-picker";
  childPicker.innerHTML = `
    <summary aria-label="Select model for spawned subagents">Child model: Same as spawner</summary>
    <div class="local-child-model-menu">
      <label for="local-child-model-select">Model for spawned subagents<select id="local-child-model-select" data-child-model></select></label>
      <p data-child-model-status role="status" aria-live="polite"></p>
      <p class="local-model-help">Specialist context limits still apply. A different child model must be routed by the active backend.</p>
    </div>`;
  const contextPicker = document.createElement("details");
  contextPicker.className = "local-context-picker";
  contextPicker.innerHTML = `
    <summary aria-label="Select context window">Context: loading…</summary>
    <div class="local-context-menu">
      <label data-context-label>Default context for new conversations <select data-context disabled></select></label>
      <p data-context-status role="status" aria-live="polite"></p>
    </div>`;
  const effortPicker = document.createElement("details");
  effortPicker.className = "local-effort-picker";
  effortPicker.hidden = true;
  effortPicker.innerHTML = `
    <summary aria-label="Reasoning effort for new conversations">Effort: Model default</summary>
    <div class="local-effort-menu">
      <label for="local-reasoning-effort">Reasoning effort</label>
      <output data-effort-value>Model default</output>
      <input id="local-reasoning-effort" data-effort type="range" min="0" max="0" step="1" value="0" aria-label="Reasoning effort level">
      <p>Model default lets the selected model choose its effort. Available levels depend on model support.</p>
    </div>`;
  const summary = picker.querySelector("summary");
  const contextSummary = contextPicker.querySelector("summary");
  const contextLabel = contextPicker.querySelector("[data-context-label]");
  const contextStatus = contextPicker.querySelector("[data-context-status]");
  const effortSummary = effortPicker.querySelector("summary");
  const list = picker.querySelector(".local-model-list");
  const contextSelect = contextPicker.querySelector("[data-context]");
  const effortSelect = effortPicker.querySelector("[data-effort]");
  const effortValue = effortPicker.querySelector("[data-effort-value]");
  const status = picker.querySelector("[data-model-status]");
  const childSummary = childPicker.querySelector("summary");
  const childModelSelect = childPicker.querySelector("[data-child-model]");
  const childModelStatus = childPicker.querySelector("[data-child-model-status]");
  let mountedComposer = null;
  let remoteModel = null;
  const requestHeaders = () => {
    let storedKey = "";
    try { storedKey = JSON.parse(localStorage.getItem("openhands-agent-server-config") || "{}").sessionApiKey || ""; } catch { /* clean setup */ }
    return { "X-Session-API-Key": window.__AGENT_CANVAS_SESSION_API_KEY__ || storedKey };
  };
  let contexts = [16384, 32768, 49152, 65536, 81920, 98304, 100000,
    131072, 163840, 196608, 200000, 229376, 245760, 250000,
    300000, 350000, 400000, 450000, 500000, 550000, 600000, 650000,
    700000, 750000, 800000, 850000, 900000, 950000, 1000000];
  let models = [];
  let contextLimit = 16384;
  let preferredContext = 32768;
  let selected = "";
  let selectedQuant = "";
  let effortLevels = ["default"];
  let selectionVersion = 0;
  let lastRefresh = 0;
  let refreshPromise = null;
  let mountedConversationId = null;
  let activeContextSyncVersion = 0;
  let activeContextApplyVersion = 0;

  const readCookie = (name) => {
    const item = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${name}=`));
    if (!item) return "";
    try { return decodeURIComponent(item.slice(name.length + 1)); } catch { return ""; }
  };
  function activeConversationId() {
    const path = location.pathname.match(/\/conversations\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:\/|$)/i);
    if (path) return path[1];
    const query = new URLSearchParams(location.search).get("conversation_id");
    return query && /^[0-9a-f-]{36}$/i.test(query) ? query : null;
  }
  const setCookie = (name, value) => {
    const secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; SameSite=Strict; Max-Age=2592000${secure}`;
  };
  const allowedEfforts = new Set(["none", "minimal", "low", "medium", "high", "xhigh", "max"]);
  const selectedEffort = () => effortLevels[Number(effortSelect.value)] || "default";
  function updateEffortValue() {
    const value = selectedEffort();
    const label = value === "default" ? "Model default" : value[0].toUpperCase() + value.slice(1);
    effortValue.textContent = label;
    effortSummary.textContent = `Effort: ${label}`;
    effortSummary.setAttribute("aria-label", `Reasoning effort for new conversations: ${label}`);
    effortSelect.setAttribute("aria-valuetext", label);
  }
  function setEffortLevels(levels, preferredEffort = "xhigh") {
    const supported = [...new Set((Array.isArray(levels) ? levels : [])
      .filter((value) => typeof value === "string")
      .map((value) => value.trim().toLowerCase())
      .filter((value) => allowedEfforts.has(value)))];
    effortLevels = ["default", ...supported];
    effortSelect.max = String(effortLevels.length - 1);
    const saved = readCookie("openhands_effort");
    const savedIndex = effortLevels.indexOf(saved);
    const xhighIndex = effortLevels.indexOf("xhigh");
    const preferredIndex = effortLevels.indexOf(preferredEffort);
    effortSelect.value = String(savedIndex > 0 ? savedIndex : preferredIndex > 0 ? preferredIndex : xhighIndex >= 0 ? xhighIndex : 0);
    effortPicker.hidden = supported.length === 0;
    updateEffortValue();
  }
  const starterContexts = contexts.filter((value) => value <= contextLimit);
  contextSelect.replaceChildren(...starterContexts.map((value) => new Option(`${value.toLocaleString()} tokens`, String(value))));
  contextSelect.value = String(starterContexts.includes(Number(readCookie("openhands_context")))
    ? Number(readCookie("openhands_context"))
    : starterContexts.includes(preferredContext) ? preferredContext : starterContexts[0]);
  contextSelect.disabled = starterContexts.length === 0;
  contextSummary.textContent = `Context: ${Number(contextSelect.value || 0).toLocaleString()}`;
  const variant = (alias, quant, context) => `openhands-${alias}-q${quant}-ctx${context}`;
  const selectedModel = () => models.find((model) => model.alias === selected);

  async function apiRequest(path, options = {}) {
    const url = path.startsWith("/api/") ? path : `${api}${path}`;
    const response = await fetch(url, {
      cache: "no-store", ...options,
      headers: { ...requestHeaders(), ...(options.headers || {}) },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.error?.message || `Request failed (${response.status})`);
    return data;
  }

  function updateContextScope() {
    const current = activeConversationId();
    const label = current ? "Context window for this conversation" : "Default context for new conversations";
    contextLabel.firstChild.textContent = `${label} `;
    contextSummary.setAttribute("aria-label", label);
  }

  async function syncActiveContext() {
    const conversationId = activeConversationId();
    const version = ++activeContextSyncVersion;
    updateContextScope();
    if (!conversationId) {
      const saved = Number(readCookie("openhands_context"));
      if ([...contextSelect.options].some((option) => Number(option.value) === saved)) {
        contextSelect.value = String(saved);
        contextSummary.textContent = `Context: ${saved.toLocaleString()}`;
      }
      contextStatus.textContent = "Saved for new conversations.";
      return;
    }
    contextStatus.textContent = "Checking this conversation’s context…";
    try {
      const conversation = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`);
      if (version !== activeContextSyncVersion || activeConversationId() !== conversationId) return;
      const effective = Number(conversation.agent?.llm?.max_input_tokens);
      if (!Number.isInteger(effective) || effective <= 0) {
        contextStatus.textContent = "Could not read this conversation’s context limit.";
        return;
      }
      const options = [...contextSelect.options].map((option) => Number(option.value));
      if (!options.includes(effective)) {
        contextSelect.add(new Option(`${effective.toLocaleString()} tokens`, String(effective)));
        [...contextSelect.options]
          .sort((a, b) => Number(a.value) - Number(b.value))
          .forEach((option) => contextSelect.add(option));
      }
      contextSelect.value = String(effective);
      contextSummary.textContent = `Context: ${effective.toLocaleString()}`;
      contextStatus.textContent = `This conversation currently uses ${effective.toLocaleString()} tokens.`;
    } catch (error) {
      if (version !== activeContextSyncVersion) return;
      contextStatus.textContent = `Could not read this conversation’s context: ${error.message}`;
    }
  }

  async function applyContextToActiveConversation() {
    const conversationId = activeConversationId();
    if (!conversationId) {
      contextStatus.textContent = "Saved for new conversations.";
      return;
    }
    const version = ++activeContextApplyVersion;
    const context = Number(contextSelect.value);
    contextStatus.textContent = "Updating this conversation’s context…";
    try {
      const result = await apiRequest("/active-context", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversationId, context }),
      });
      if (version !== activeContextApplyVersion || activeConversationId() !== conversationId) return;
      const conversation = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`);
      if (version !== activeContextApplyVersion || activeConversationId() !== conversationId) return;
      const effective = Number(conversation.agent?.llm?.max_input_tokens);
      if (effective !== Number(result.context)) {
        throw new Error("OpenHands did not confirm the selected context as active.");
      }
      contextSelect.value = String(effective);
      contextSummary.textContent = `Context: ${effective.toLocaleString()}`;
      contextStatus.textContent = `This conversation is set to ${effective.toLocaleString()} tokens. Usage details refresh after its next model reply.`;
    } catch (error) {
      if (version !== activeContextApplyVersion) return;
      contextStatus.textContent = `Saved for new conversations; this conversation was not updated: ${error.message}`;
    }
  }

  function saveSelection({ persistEffort = true } = {}) {
    if (!selected) {
      if (!remoteModel) return;
      setCookie("openhands_context", contextSelect.value || String(preferredContext));
      if (persistEffort) {
        const effort = selectedEffort();
        setCookie("openhands_effort", effort === "default" ? "" : effort);
      }
      return;
    }
    setCookie("openhands_model", selected);
    setCookie("openhands_quant", selectedQuant);
    setCookie("openhands_context", contextSelect.value || String(preferredContext));
    const effort = selectedEffort();
    if (persistEffort) setCookie("openhands_effort", effort === "default" ? "" : effort);
    const model = selectedModel();
    summary.textContent = `Spawner: ${model?.label || selected}${selectedQuant ? ` (${selectedQuant})` : ""}`;
    contextSummary.textContent = `Context: ${Number(contextSelect.value || 0).toLocaleString()}`;
    updateEffortValue();
  }

  function renderChildModels() {
    const savedAlias = readCookie("openhands_child_model");
    const savedQuant = readCookie("openhands_child_quant");
    const savedChoice = savedAlias && savedQuant ? `${savedAlias}|${savedQuant}` : "";
    const choices = models.flatMap((model) => (model.quantizations || [])
      .filter((choice) => choice.downloaded && choice.routed)
      .map((choice) => ({
        value: `${model.alias}|${choice.quant}`,
        label: `${model.label} (${choice.quant})`,
      })));
    childModelSelect.replaceChildren(new Option("Same as spawner", ""));
    childModelSelect.append(...choices.map((choice) => new Option(choice.label, choice.value)));
    const availableValues = new Set(choices.map((choice) => choice.value));
    if (savedChoice && availableValues.has(savedChoice)) {
      childModelSelect.value = savedChoice;
      childSummary.textContent = `Child: ${choices.find((choice) => choice.value === savedChoice)?.label || "Selected model"}`;
      childModelStatus.textContent = "";
    } else {
      childModelSelect.value = "";
      childSummary.textContent = "Child: Same as spawner";
      if (savedChoice) {
        setCookie("openhands_child_model", "");
        setCookie("openhands_child_quant", "");
        childModelStatus.textContent = "The saved child model is not routed by this backend; using the spawner model.";
      } else if (!choices.some((choice) => choice.value !== `${selected}|${selectedQuant}`)) {
        childModelStatus.textContent = "This backend exposes one model route. Use a multi-model backend to choose a different child model.";
      } else {
        childModelStatus.textContent = "Child calls use the spawner model unless you choose another routed model.";
      }
    }
  }

  function saveChildModelSelection() {
    const [alias = "", quant = ""] = childModelSelect.value.split("|");
    setCookie("openhands_child_model", alias);
    setCookie("openhands_child_quant", quant);
    const option = childModelSelect.selectedOptions[0];
    childSummary.textContent = alias ? `Child: ${option?.textContent || alias}` : "Child: Same as spawner";
    childModelStatus.textContent = alias
      ? "Selected for new conversations. Specialist context limits still apply."
      : "Child calls use the spawner model.";
  }

  function selectModel(model, quant = model.quant) {
    const choice = model.quantizations?.find((item) => item.quant === quant);
    if (!choice?.downloaded || !choice.routed) return;
    const version = ++selectionVersion;
    selected = model.alias;
    selectedQuant = quant;
    renderModels();
    const modelLimit = Math.min(contextLimit, Number(model.context_limit) || contextLimit);
    const availableContexts = contexts.filter((value) => value <= modelLimit);
    const savedContext = Number(readCookie("openhands_context"));
    const defaultContext = availableContexts.includes(preferredContext) ? preferredContext : availableContexts[0];
    contextSelect.replaceChildren(...availableContexts.map((value) => new Option(`${value.toLocaleString()} tokens`, String(value))));
    contextSelect.value = availableContexts.includes(savedContext) ? String(savedContext) : String(defaultContext);
    contextSelect.disabled = availableContexts.length === 0;
    contextSummary.textContent = `Context: ${Number(contextSelect.value || 0).toLocaleString()}`;
    setEffortLevels([]);
    saveSelection({ persistEffort: false });
    status.textContent = "Checking model capabilities…";
    const modelContext = model.default_context || defaultContext;
    const id = variant(model.alias, quant, modelContext);
    apiRequest(`/properties?model=${encodeURIComponent(id)}`).then((result) => {
      if (version !== selectionVersion) return;
      const maxContext = Math.min(
        modelLimit,
        Number(result.context_limit) || modelLimit,
        Number(result.context_train) || modelLimit,
      );
      const options = contexts.filter((value) => value <= maxContext);
      if (modelContext <= maxContext && !options.includes(modelContext)) options.push(modelContext);
      contextSelect.replaceChildren(...options.sort((a, b) => a - b).map((value) => new Option(`${value.toLocaleString()} tokens`, String(value))));
      contextSelect.value = options.includes(savedContext) ? String(savedContext) : String(options.includes(defaultContext) ? defaultContext : options[0]);
      contextSelect.disabled = false;
      setEffortLevels(result.reasoning_effort_levels);
      status.textContent = "";
      saveSelection();
      syncActiveContext();
    }).catch((error) => {
      if (version !== selectionVersion) return;
      const fallbackContexts = contexts.filter((value) => value >= 16384 && value <= modelLimit);
      contextSelect.replaceChildren(...fallbackContexts.map((value) => new Option(`${value.toLocaleString()} tokens`, String(value))));
      const savedContext = Number(readCookie("openhands_context"));
      contextSelect.value = String(fallbackContexts.includes(savedContext)
        ? savedContext
        : fallbackContexts.includes(preferredContext) ? preferredContext : fallbackContexts[0]);
      setEffortLevels([]);
      status.textContent = `Could not inspect capabilities: ${error.message}`;
      saveSelection();
      syncActiveContext();
    });
  }

  async function watchDownload(model, choice, button) {
    button.disabled = true;
    const row = button.closest(".local-model-quant-row");
    const progress = row.querySelector("progress");
    const state = row.querySelector("[data-download-status]");
    progress.hidden = false;
    progress.value = 0;
    state.textContent = "Starting download…";
    try {
      const context = Math.min(16384, contextLimit);
      const started = await apiRequest("/download", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ alias: model.alias, quant: choice.quant, context }),
      });
      if (started.error) throw new Error(started.error.message || "Download failed to start.");
      const response = await fetch(`${api}/events`, { headers: requestHeaders(), cache: "no-store" });
      if (!response.ok || !response.body) throw new Error("Could not connect to download progress.");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let pending = "";
      let eventType = "";
      let finished = false;
      while (!finished) {
        const { value, done } = await reader.read();
        if (done) break;
        pending += decoder.decode(value, { stream: true });
        const lines = pending.split(/\r?\n/);
        pending = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("event:")) { eventType = line.slice(6).trim(); continue; }
          const raw = line.startsWith("data:") ? line.slice(5).trim() : line.trim();
          if (!raw.startsWith("{")) continue;
          let event;
          try { event = JSON.parse(raw); } catch { continue; }
          event.event ||= eventType;
          eventType = "";
          if (event.model && event.model !== choice.model_id) continue;
          if (event.event === "download_progress" || event.data && typeof event.data === "object") {
            const progressData = event.data?.progress || event.data || {};
            const files = Object.values(progressData).filter((item) => item && Number.isFinite(item.done) && Number.isFinite(item.total));
            const total = files.reduce((sum, file) => sum + file.total, 0);
            const doneBytes = files.reduce((sum, file) => sum + file.done, 0);
            if (total > 0) {
              progress.value = Math.floor(100 * doneBytes / total);
              state.textContent = `Downloading ${progress.value}%`;
            }
          }
          if (event.event === "download_finished" || event.event === "download_failed") {
            finished = true;
            if (event.event === "download_failed") throw new Error(event.data?.error || "Model download failed.");
            state.textContent = "Download complete";
          }
        }
      }
      await reader.cancel().catch(() => {});
      await refresh(true);
    } catch (error) {
      state.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  }

  function renderModels() {
    list.replaceChildren();
    const familyFor = (model) => {
      const name = `${model.alias} ${model.label}`.toLowerCase();
      for (const [family, pattern] of [["Nemotron", /nemotron/], ["Qwen", /qwen/], ["Llama", /llama/], ["DeepSeek", /deepseek/], ["Gemma", /gemma/], ["GPT-OSS", /gpt[- ]oss/], ["GLM", /\bglm\b/]]) {
        if (pattern.test(name)) return family;
      }
      return "Other models";
    };
    const families = new Map();
    for (const model of models) {
      const family = familyFor(model);
      if (!families.has(family)) families.set(family, []);
      families.get(family).push(model);
    }
    for (const [family, familyModels] of families) {
      const familyRow = document.createElement("details");
      familyRow.className = "local-model-family";
      const familySummary = document.createElement("summary");
      familySummary.textContent = `${family} · ${familyModels.length} models`;
      if (familyModels.some((model) => model.quantizations?.some((choice) => choice.downloaded))) familySummary.classList.add("is-ready");
      familyRow.append(familySummary);
      for (const model of familyModels) {
        const modelRow = document.createElement("details");
        modelRow.className = "local-model-row";
        const modelSummary = document.createElement("summary");
        const choices = model.quantizations || [{ quant: model.quant, downloaded: model.downloaded, status: model.status, model_id: model.default_model_id }];
        modelSummary.textContent = `${model.label}${model.alias === selected ? ` · selected ${selectedQuant}` : ""}`;
        if (choices.some((choice) => choice.downloaded)) modelSummary.classList.add("is-ready");
        modelRow.append(modelSummary);
        for (const choice of choices) {
          const quantRow = document.createElement("div");
          quantRow.className = "local-model-quant-row";
          const choose = document.createElement("button");
          choose.type = "button";
          choose.className = "local-model-choice";
          choose.textContent = `${choice.quant}${choice.downloaded ? " · ready" : ""}`;
          choose.disabled = !choice.downloaded || !choice.routed;
          if (choice.downloaded && !choice.routed) choose.title = "This model is downloaded but not routed by the active backend.";
          choose.setAttribute("aria-pressed", String(model.alias === selected && choice.quant === selectedQuant));
          choose.addEventListener("click", () => selectModel(model, choice.quant));
          const download = document.createElement("button");
          download.type = "button";
          download.className = "local-model-download";
          const downloading = choice.status === "downloading";
          const downloadable = choice.downloadable !== false;
          download.textContent = choice.downloaded ? "Ready" : downloading ? "Downloading" : downloadable ? "Download" : "Use setup.sh";
          download.disabled = choice.downloaded || downloading || !downloadable;
          if (!downloadable) download.title = "This backend does not support downloads from OpenHands. Use setup.sh or start.sh.";
          download.addEventListener("click", () => watchDownload(model, choice, download));
          const progress = document.createElement("progress");
          progress.max = 100;
          progress.hidden = !downloading;
          const progressText = document.createElement("span");
          progressText.dataset.downloadStatus = "";
          progressText.className = "local-model-download-status";
          if (choice.downloaded && !choice.routed) progressText.textContent = "Downloaded; restart the stack with this model to enable it";
          else if (!choice.downloadable && !choice.downloaded) progressText.textContent = "Install with setup.sh or start.sh for this backend";
          if (downloading) {
            const files = Object.values(choice.progress || {}).filter((item) => item && Number.isFinite(item.done) && Number.isFinite(item.total));
            const total = files.reduce((sum, file) => sum + file.total, 0);
            const doneBytes = files.reduce((sum, file) => sum + file.done, 0);
            progress.value = total ? Math.floor(100 * doneBytes / total) : 0;
            progressText.textContent = total ? `Downloading ${progress.value}%` : "Download in progress";
          }
          quantRow.append(choose, download, progress, progressText);
          modelRow.append(quantRow);
        }
        familyRow.append(modelRow);
      }
      list.append(familyRow);
    }
  }

  async function refresh(force = false) {
    if (!force && models.length && Date.now() - lastRefresh < 15000) return;
    if (refreshPromise) return refreshPromise;
    status.textContent = "Refreshing model list…";
    refreshPromise = (async () => { try {
      const result = await apiRequest("/catalog");
      models = result.models || [];
      lastRefresh = Date.now();
      contextLimit = Number(result.context_limit) || 16384;
      contexts = result.contexts?.length ? result.contexts : contexts.filter((value) => value <= contextLimit);
      preferredContext = Number(result.default_context) || 32768;
      const initialContexts = contexts.filter((value) => value <= contextLimit);
      contextSelect.replaceChildren(...initialContexts.map((value) => new Option(`${value.toLocaleString()} tokens`, String(value))));
      const savedContext = Number(readCookie("openhands_context"));
      contextSelect.value = String(initialContexts.includes(savedContext)
        ? savedContext
        : initialContexts.includes(preferredContext) ? preferredContext : initialContexts[0]);
      contextSelect.disabled = initialContexts.length === 0;
      contextSummary.textContent = `Context: ${Number(contextSelect.value || 0).toLocaleString()}`;
      if (result.remote_model) {
        remoteModel = result.remote_model;
        selected = "";
        selectedQuant = "";
        setCookie("openhands_model", "");
        setCookie("openhands_quant", "");
        setCookie("openhands_child_model", "");
        setCookie("openhands_child_quant", "");
        picker.querySelector(".local-model-menu").hidden = true;
        picker.classList.add("remote-model");
        summary.textContent = `Spawner: ${remoteModel.label}`;
        summary.setAttribute("aria-label", `Spawner model: ${remoteModel.label}`);
        summary.style.listStyle = "none";
        summary.style.cursor = "default";
        setEffortLevels(result.reasoning_effort_levels, result.default_reasoning_effort || "default");
        saveSelection();
        renderChildModels();
        childPicker.hidden = true;
        status.textContent = "OpenRouter model is ready for new conversations.";
        syncActiveContext();
        return;
      }
      remoteModel = null;
      picker.querySelector(".local-model-menu").hidden = false;
      picker.classList.remove("remote-model");
      summary.removeAttribute("aria-label");
      summary.style.listStyle = "";
      summary.style.cursor = "";
      childPicker.hidden = false;
      renderModels();
      const current = models.find((model) => model.alias === selected);
      const currentQuant = current?.quantizations?.find((item) => item.quant === selectedQuant);
      if (!selected || !currentQuant?.downloaded || !currentQuant?.routed) {
        const initial = initialModelChoice(models, {
          savedAlias: readCookie("openhands_model"),
          savedQuant: readCookie("openhands_quant"),
          defaultAlias: result.default_alias,
        });
        if (initial) selectModel(initial.model, initial.choice.quant);
        else {
          selected = "";
          selectedQuant = "";
          setCookie("openhands_model", "");
          setCookie("openhands_quant", "");
          renderModels();
          summary.textContent = "Spawner: no routed model ready";
          status.textContent = "No downloaded model is enabled by the active backend.";
        }
      } else {
        saveSelection();
      }
      renderChildModels();
      if (!status.textContent.startsWith("Checking model")) status.textContent = "";
      syncActiveContext();
    } catch (error) {
      status.textContent = error.message;
    } finally { refreshPromise = null; } })();
    return refreshPromise;
  }

  contextSelect.addEventListener("change", () => {
    saveSelection();
    applyContextToActiveConversation();
  });
  effortSelect.addEventListener("change", saveSelection);
  childModelSelect.addEventListener("change", () => {
    saveChildModelSelection();
    childPicker.open = false;
  });
  picker.querySelector("[data-refresh]").addEventListener("click", () => refresh(true));
  picker.addEventListener("click", (event) => {
    if (remoteModel && event.target === summary) event.preventDefault();
  });
  picker.addEventListener("toggle", () => { if (picker.open) refresh(); });
  picker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { picker.open = false; summary.focus(); }
  });
  contextPicker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { contextPicker.open = false; contextSummary.focus(); }
  });
  effortPicker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { effortPicker.open = false; effortSummary.focus(); }
  });
  childPicker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { childPicker.open = false; childSummary.focus(); }
  });
  contextSelect.addEventListener("change", () => { saveSelection(); contextPicker.open = false; });
  effortSelect.addEventListener("input", updateEffortValue);
  effortSelect.addEventListener("change", () => { saveSelection(); effortPicker.open = false; });
  document.addEventListener("pointerdown", (event) => {
    if (!picker.contains(event.target)) picker.open = false;
    if (!contextPicker.contains(event.target)) contextPicker.open = false;
    if (!effortPicker.contains(event.target)) effortPicker.open = false;
    if (!childPicker.contains(event.target)) childPicker.open = false;
  });

  // The canvas renders a new composer when navigating between home and a
  // conversation. Mount beside its built-in agent/profile controls and watch
  // for React replacing that area.
  function mountInComposer() {
    const profile = document.querySelector('[data-testid="chat-input-llm-profile"]');
    const actions = profile?.closest('[data-testid="chat-input-actions"]')
      || profile?.parentElement?.parentElement;
    if (!actions) return;
    const conversationId = activeConversationId();
    if (conversationId !== mountedConversationId) {
      mountedConversationId = conversationId;
      updateContextScope();
      if (conversationId) syncActiveContext();
    }
    if (mountedComposer !== actions || !actions.contains(picker) || !actions.contains(childPicker) || !actions.contains(contextPicker) || !actions.contains(effortPicker)) {
      picker.remove();
      childPicker.remove();
      contextPicker.remove();
      effortPicker.remove();
      actions.append(picker, childPicker, effortPicker, contextPicker);
      mountedComposer = actions;
    }
  }
  const observer = new MutationObserver(mountInComposer);
  observer.observe(document.body, { childList: true, subtree: true });
  mountInComposer();
  refresh();
})();
