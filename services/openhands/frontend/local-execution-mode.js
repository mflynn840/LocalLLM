(() => {
  const dock = document.createElement("div");
  dock.className = "local-execution-dock";

  const picker = document.createElement("details");
  picker.className = "local-execution-picker";
  picker.innerHTML = `
    <summary aria-label="Execution mode for new conversations">Execution: My PC (WSL)</summary>
    <div class="local-execution-menu">
      <strong>Run new chats in</strong>
      <button type="button" data-mode="docker">Docker</button>
      <button type="button" data-mode="wsl" disabled>My PC (WSL)</button>
      <p>My PC (WSL) runs commands as your WSL user and can access your files. Docker stays in the mounted project.</p>
      <span role="status" aria-live="polite"></span>
    </div>`;
  const summary = picker.querySelector("summary");
  const status = picker.querySelector("[role=status]");
  const buttons = [...picker.querySelectorAll("button")];
  const host = buttons.find((button) => button.dataset.mode === "wsl");
  const savedMode = () => !document.cookie.split(";").some((value) => value.trim() === "openhands_terminal=docker");
  const displayMode = () => {
    summary.textContent = savedMode() ? "Execution: My PC (WSL)" : "Execution: Docker";
    for (const button of buttons) {
      button.setAttribute("aria-pressed", String(button.dataset.mode === (savedMode() ? "wsl" : "docker")));
    }
  };
  const refreshExecution = async () => {
    host.disabled = true;
    try {
      const result = await fetch("/canvas/local-execution/status", { cache: "no-store" });
      if (!result.ok) throw new Error();
      host.disabled = !(await result.json()).available;
    } catch {
      host.disabled = true;
    }
    status.textContent = host.disabled ? "WSL terminal unavailable." : "";
  };

  const workspacePicker = document.createElement("details");
  workspacePicker.className = "local-workspace-picker";
  workspacePicker.innerHTML = `
    <summary aria-label="Workspace for this conversation">Workspace: loading…</summary>
    <div class="local-workspace-menu">
      <label for="local-workspace-select">Workspace<select id="local-workspace-select" data-workspace disabled></select></label>
      <label for="local-workspace-access">File access for new conversations
        <select id="local-workspace-access" data-workspace-access>
          <option value="workspace">Selected workspace only</option>
          <option value="home">Full access · WSL user home</option>
        </select>
      </label>
      <p data-workspace-access-status role="status" aria-live="polite"></p>
      <button type="button" data-open-folder>Open folder…</button>
      <p data-workspace-status role="status" aria-live="polite"></p>
    </div>`;
  const workspaceSummary = workspacePicker.querySelector("summary");
  const workspaceSelect = workspacePicker.querySelector("[data-workspace]");
  const workspaceAccessSelect = workspacePicker.querySelector("[data-workspace-access]");
  const workspaceAccessStatus = workspacePicker.querySelector("[data-workspace-access-status]");
  const openFolderButton = workspacePicker.querySelector("[data-open-folder]");
  const workspaceStatus = workspacePicker.querySelector("[data-workspace-status]");
  const folderFlowStorageKey = "openhands_workspace_folder_flow";
  const pendingWorkspaceStorageKey = "openhands_pending_workspace_switch";
  const folderFlowErrorStorageKey = "openhands_workspace_folder_error";
  let activeWorkspacePath = "";
  let activeWorkspaceSyncVersion = 0;
  let activeWorkspaceApplyVersion = 0;

  const readCookie = (name) => {
    const item = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${name}=`));
    if (!item) return "";
    try { return decodeURIComponent(item.slice(name.length + 1)); } catch { return ""; }
  };
  const workspaceAccess = () => readCookie("openhands_workspace_access") === "home" ? "home" : "workspace";
  const workspaceAccessLabel = (value) => value === "home" ? "Full access · WSL user home" : "Selected workspace only";
  function syncWorkspaceAccess() {
    const value = workspaceAccess();
    workspaceAccessSelect.value = value;
    workspaceAccessStatus.textContent = activeConversationId()
      ? `${workspaceAccessLabel(value)} is saved for new conversations. Existing conversations keep their current file access.`
      : `${workspaceAccessLabel(value)} is saved for new conversations.`;
  }
  const setCookie = (name, value) => {
    const secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; SameSite=Strict; Max-Age=2592000${secure}`;
  };
  function activeConversationId() {
    const path = location.pathname.match(/\/conversations\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:\/|$)/i);
    if (path) return path[1];
    const query = new URLSearchParams(location.search).get("conversation_id");
    return query && /^[0-9a-f-]{36}$/i.test(query) ? query : null;
  }
  const requestHeaders = () => {
    let storedKey = "";
    try { storedKey = JSON.parse(localStorage.getItem("openhands-agent-server-config") || "{}").sessionApiKey || ""; } catch { /* clean setup */ }
    return { "X-Session-API-Key": window.__AGENT_CANVAS_SESSION_API_KEY__ || storedKey };
  };
  async function apiRequest(path, options = {}) {
    const url = path.startsWith("/api/") ? path : `/canvas/local-models${path}`;
    const response = await fetch(url, {
      cache: "no-store", ...options,
      headers: { ...requestHeaders(), ...(options.headers || {}) },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.error?.message || `Request failed (${response.status})`);
    return data;
  }
  function readSessionObject(key) {
    try { return JSON.parse(sessionStorage.getItem(key) || "null"); } catch { return null; }
  }
  function saveSessionObject(key, value) {
    try { sessionStorage.setItem(key, JSON.stringify(value)); } catch { /* storage may be disabled */ }
  }
  function homePath() {
    const conversationMarker = location.pathname.indexOf("/conversations/");
    if (conversationMarker >= 0) return `${location.pathname.slice(0, conversationMarker + 1)}`;
    if (location.pathname === "/canvas" || location.pathname.startsWith("/canvas/")) return "/canvas/";
    return "/";
  }
  function folderReturnUrl() {
    return `${location.pathname}${location.search}${location.hash}`;
  }
  function visibleNativeAddButton() {
    const button = document.querySelector('[data-testid="add-workspaces-button"]');
    return button && button.getClientRects().length > 0 ? button : null;
  }
  function openNativeFolderPicker() {
    const conversationId = activeConversationId();
    const flow = {
      conversationId,
      returnUrl: conversationId ? folderReturnUrl() : null,
      selectedPath: null,
      processing: false,
    };
    saveSessionObject(folderFlowStorageKey, flow);
    workspacePicker.open = false;

    const nativeAddButton = visibleNativeAddButton();
    if (nativeAddButton) {
      launchNativeFolderModal(flow);
      return;
    }
    const destination = new URL(homePath(), location.origin);
    destination.searchParams.set("openhands_open_folder", "1");
    location.assign(destination.href);
  }
  function failFolderFlow(message, flow) {
    try { sessionStorage.setItem(folderFlowErrorStorageKey, message); } catch { /* storage may be disabled */ }
    try { sessionStorage.removeItem(folderFlowStorageKey); } catch { /* storage may be disabled */ }
    if (flow?.returnUrl) location.assign(flow.returnUrl);
    else workspaceStatus.textContent = message;
  }
  async function finishFolderSelection(flow, path) {
    if (flow.processing) return;
    flow.processing = true;
    saveSessionObject(folderFlowStorageKey, flow);
    try {
      let registered = false;
      for (let attempt = 0; attempt < 60; attempt += 1) {
        const result = await apiRequest("/api/workspaces");
        registered = Array.isArray(result.workspaces) && result.workspaces.some((item) => item.path === path);
        if (registered) break;
        await new Promise((resolve) => setTimeout(resolve, 250));
      }
      if (!registered) throw new Error("OpenHands did not confirm that this folder was added.");
      try { sessionStorage.removeItem(folderFlowStorageKey); } catch { /* storage may be disabled */ }
      if (flow.returnUrl && flow.conversationId) {
        saveSessionObject(pendingWorkspaceStorageKey, { conversationId: flow.conversationId, path });
        location.assign(flow.returnUrl);
      } else {
        setCookie("openhands_workspace", path);
        await refreshWorkspaces();
        workspaceStatus.textContent = `Saved ${path} for new conversations.`;
      }
    } catch (error) {
      failFolderFlow(`Folder was not selected: ${error.message}`, flow);
    }
  }
  function launchNativeFolderModal(flow) {
    let modalSeen = false;
    const observer = new MutationObserver(() => {
      const modal = document.querySelector('[data-testid="folder-browser-modal"]');
      if (modal) modalSeen = true;
      if (modalSeen && !modal && !flow.selectedPath) {
        observer.disconnect();
        if (flow.returnUrl) {
          try { sessionStorage.removeItem(folderFlowStorageKey); } catch { /* storage may be disabled */ }
          location.assign(flow.returnUrl);
        } else {
          try { sessionStorage.removeItem(folderFlowStorageKey); } catch { /* storage may be disabled */ }
        }
      }
    });
    observer.observe(document.documentElement, { childList: true, subtree: true });
    const nativeAddButton = visibleNativeAddButton();
    if (nativeAddButton) nativeAddButton.click();
  }
  function openFolderPickerOnHome() {
    const query = new URLSearchParams(location.search);
    if (query.get("openhands_open_folder") !== "1") return;
    query.delete("openhands_open_folder");
    const cleanUrl = `${location.pathname}${query.size ? `?${query}` : ""}${location.hash}`;
    history.replaceState(history.state, "", cleanUrl);
    const flow = readSessionObject(folderFlowStorageKey);
    if (!flow) return;
    let attempts = 0;
    let finished = false;
    const stop = (errorMessage) => {
      if (finished) return;
      finished = true;
      clearInterval(timer);
      observer.disconnect();
      if (errorMessage) failFolderFlow(errorMessage, flow);
    };
    const tryOpen = () => {
      if (finished) return;
      const nativeAddButton = visibleNativeAddButton();
      attempts += 1;
      if (nativeAddButton) {
        finished = true;
        clearInterval(timer);
        observer.disconnect();
        launchNativeFolderModal(flow);
      } else if (attempts >= 80) {
        stop("OpenHands’ folder selector did not appear.");
      }
    };
    const observer = new MutationObserver(tryOpen);
    observer.observe(document.documentElement, { childList: true, subtree: true });
    const timer = setInterval(tryOpen, 250);
    tryOpen();
  }
  function updateWorkspaceSummary(path) {
    const option = [...workspaceSelect.options].find((item) => item.value === path);
    const label = option?.dataset.label || option?.textContent || path || "Choose workspace";
    workspaceSummary.textContent = `Workspace: ${label}`;
    workspaceSummary.setAttribute("aria-label", `Workspace for this conversation: ${label}`);
  }
  async function syncWorkspace() {
    const conversationId = activeConversationId();
    const version = ++activeWorkspaceSyncVersion;
    if (!conversationId) {
      const saved = readCookie("openhands_workspace");
      const selected = [...workspaceSelect.options].some((option) => option.value === saved)
        ? saved
        : workspaceSelect.options[0]?.value || "";
      activeWorkspacePath = selected;
      workspaceSelect.value = selected;
      workspaceSelect.disabled = !selected;
      updateWorkspaceSummary(selected);
      workspaceStatus.textContent = selected ? "Saved for new conversations." : "No mounted workspaces are available.";
      syncWorkspaceAccess();
      return;
    }
    workspaceStatus.textContent = "Checking this conversation’s workspace…";
    try {
      const conversation = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`);
      if (version !== activeWorkspaceSyncVersion || activeConversationId() !== conversationId) return;
      const workingDir = conversation.workspace?.working_dir;
      if (typeof workingDir !== "string" || !workingDir) throw new Error("OpenHands did not report a workspace path.");
      if (![...workspaceSelect.options].some((option) => option.value === workingDir)) {
        const option = new Option(`${workingDir} · current`, workingDir);
        option.dataset.label = workingDir;
        option.disabled = true;
        workspaceSelect.add(option, 0);
      }
      activeWorkspacePath = workingDir;
      workspaceSelect.value = workingDir;
      workspaceSelect.disabled = false;
      updateWorkspaceSummary(workingDir);
      workspaceStatus.textContent = `This conversation uses ${workingDir}. The agent must be idle to change it.`;
      syncWorkspaceAccess();
      const currentAccess = conversation.tags?.localfsaccess === "home" ? "home" : "workspace";
      workspaceAccessStatus.textContent = `${workspaceAccessLabel(workspaceAccess())} is saved for new conversations. This conversation uses ${workspaceAccessLabel(currentAccess)}.`;
    } catch (error) {
      if (version !== activeWorkspaceSyncVersion) return;
      workspaceStatus.textContent = `Could not read this conversation’s workspace: ${error.message}`;
    }
  }
  async function refreshWorkspaces() {
    try {
      const result = await apiRequest("/workspaces");
      const workspaces = Array.isArray(result.workspaces) ? result.workspaces : [];
      const pending = readSessionObject(pendingWorkspaceStorageKey);
      if (pending?.conversationId === activeConversationId() &&
          !workspaces.some((workspace) => workspace.path === pending.path)) {
        workspaces.push({ path: pending.path, label: pending.path });
      }
      workspaceSelect.replaceChildren(...workspaces.map((workspace) => {
        const option = new Option(workspace.label || workspace.path, workspace.path);
        option.dataset.label = workspace.label || workspace.path;
        return option;
      }));
      if (workspaces.length) {
        await syncWorkspace();
        if (pending?.conversationId === activeConversationId()) {
          workspaceSelect.value = pending.path;
          await applyWorkspace();
          try { sessionStorage.removeItem(pendingWorkspaceStorageKey); } catch { /* storage may be disabled */ }
        }
      }
      else {
        workspaceSelect.disabled = true;
        workspaceStatus.textContent = "No mounted workspaces are available.";
      }
      const flowError = sessionStorage.getItem(folderFlowErrorStorageKey);
      if (flowError) {
        workspaceStatus.textContent = flowError;
        sessionStorage.removeItem(folderFlowErrorStorageKey);
      }
    } catch (error) {
      workspaceSelect.disabled = true;
      workspaceStatus.textContent = `Could not load workspaces: ${error.message}`;
    }
  }
  async function applyWorkspace() {
    const workingDir = workspaceSelect.value;
    if (!workingDir) return;
    const conversationId = activeConversationId();
    if (!conversationId) {
      setCookie("openhands_workspace", workingDir);
      activeWorkspacePath = workingDir;
      updateWorkspaceSummary(workingDir);
      workspaceStatus.textContent = "Saved for new conversations.";
      workspacePicker.open = false;
      return;
    }
    const version = ++activeWorkspaceApplyVersion;
    workspaceSelect.disabled = true;
    workspaceStatus.textContent = "Switching this conversation’s workspace…";
    try {
      const result = await apiRequest("/active-workspace", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversationId, working_dir: workingDir }),
      });
      if (version !== activeWorkspaceApplyVersion || activeConversationId() !== conversationId) return;
      const conversation = await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}`);
      if (version !== activeWorkspaceApplyVersion || activeConversationId() !== conversationId) return;
      if (result.working_dir !== workingDir || conversation.workspace?.working_dir !== workingDir) {
        throw new Error("OpenHands did not confirm the selected workspace as active.");
      }
      setCookie("openhands_workspace", workingDir);
      activeWorkspacePath = workingDir;
      workspaceSelect.value = workingDir;
      updateWorkspaceSummary(workingDir);
      workspaceStatus.textContent = `This conversation now uses ${workingDir}.`;
      workspacePicker.open = false;
      try { sessionStorage.removeItem(pendingWorkspaceStorageKey); } catch { /* storage may be disabled */ }
    } catch (error) {
      if (version !== activeWorkspaceApplyVersion) return;
      workspaceSelect.value = activeWorkspacePath;
      updateWorkspaceSummary(activeWorkspacePath);
      workspaceStatus.textContent = `Workspace was not changed: ${error.message}`;
    } finally {
      if (version === activeWorkspaceApplyVersion) workspaceSelect.disabled = false;
    }
  }

  for (const button of buttons) {
    button.addEventListener("click", () => {
      setCookie("openhands_terminal", button.dataset.mode);
      displayMode();
      picker.open = false;
      summary.focus();
    });
  }
  picker.addEventListener("toggle", () => { if (picker.open) refreshExecution(); });
  picker.addEventListener("toggle", () => { if (picker.open) workspacePicker.open = false; });
  picker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { picker.open = false; summary.focus(); }
  });
  workspacePicker.addEventListener("toggle", () => { if (workspacePicker.open) picker.open = false; });
  workspacePicker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { workspacePicker.open = false; workspaceSummary.focus(); }
  });
  workspaceSelect.addEventListener("change", applyWorkspace);
  workspaceAccessSelect.addEventListener("change", () => {
    const value = workspaceAccessSelect.value === "home" ? "home" : "workspace";
    setCookie("openhands_workspace_access", value);
    syncWorkspaceAccess();
  });
  openFolderButton.addEventListener("click", openNativeFolderPicker);
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (!target || typeof target.closest !== "function") return;
    const flow = readSessionObject(folderFlowStorageKey);
    if (!flow) return;
    if (target.closest('[data-testid="folder-browser-cancel"]')) {
      try { sessionStorage.removeItem(folderFlowStorageKey); } catch { /* storage may be disabled */ }
      if (flow.returnUrl) location.assign(flow.returnUrl);
      return;
    }
    if (!target.closest('[data-testid="folder-browser-use"]')) return;
    const path = document.querySelector('[data-testid="folder-browser-current-path"]')?.textContent?.trim();
    if (!path) return;
    flow.selectedPath = path;
    saveSessionObject(folderFlowStorageKey, flow);
    finishFolderSelection(flow, path);
  }, true);
  document.addEventListener("pointerdown", (event) => {
    if (!picker.contains(event.target)) picker.open = false;
    if (!workspacePicker.contains(event.target)) workspacePicker.open = false;
  });
  dock.append(workspacePicker, picker);
  document.body.append(dock);
  displayMode();
  syncWorkspaceAccess();
  refreshWorkspaces();
  openFolderPickerOnHome();

  let lastConversationId = activeConversationId();
  const watchConversation = () => {
    const conversationId = activeConversationId();
    if (conversationId !== lastConversationId) {
      lastConversationId = conversationId;
      syncWorkspace();
    }
  };
  const observer = new MutationObserver(watchConversation);
  observer.observe(document.body, { childList: true, subtree: true });
  window.addEventListener("popstate", watchConversation);
  window.addEventListener("hashchange", watchConversation);
})();
