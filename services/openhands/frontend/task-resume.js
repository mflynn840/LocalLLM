(() => {
  const pollIntervalMs = 7000;
  const retryRunAfterMs = 30000;
  const leaseDurationMs = 60000;
  const maxEventPages = 100;
  const storagePrefix = "openhands_task_resume_v1:";
  const watchlistKey = "openhands_task_resume_watchlist_v1";
  const messageMarker = "[OpenHands automatic task-list resume]";
  const resumeMessage = `${messageMarker}\n` +
    "Continue this existing task from the current conversation and workspace. Read the current task list, " +
    "resume at the first unfinished item, and do not redo tasks already marked done. Complete and verify every " +
    "remaining item, updating the tracker only after there is evidence. Continue until every task is done. If a " +
    "task is blocked by user input or required approval, preserve the blocker and stop instead of guessing or " +
    "treating it as complete.";
  const owner = globalThis.crypto?.randomUUID?.() ||
    `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  let activeId = null;
  let nextGeneration = 0;
  const monitored = new Map();
  const monitorTimers = new Map();
  const activeLoops = new Set();

  function sessionKey() {
    try {
      const config = JSON.parse(localStorage.getItem("openhands-agent-server-config") || "{}");
      return window.__AGENT_CANVAS_SESSION_API_KEY__ || config.sessionApiKey || "";
    } catch {
      return window.__AGENT_CANVAS_SESSION_API_KEY__ || "";
    }
  }

  async function apiRequest(path, options = {}) {
    const response = await fetch(path, {
      cache: "no-store",
      ...options,
      headers: {
        "X-Session-API-Key": sessionKey(),
        ...(options.headers || {}),
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || data.error?.message || `Request failed (${response.status})`);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function activeConversationId() {
    const path = location.pathname.match(
      /\/conversations\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:\/|$)/i,
    );
    if (path) return path[1];
    const query = new URLSearchParams(location.search).get("conversation_id");
    return query && /^[0-9a-f-]{36}$/i.test(query) ? query : null;
  }

  function stateKey(conversationId) {
    return `${storagePrefix}${conversationId}`;
  }

  function readState(conversationId) {
    try {
      const value = JSON.parse(localStorage.getItem(stateKey(conversationId)) || "null");
      if (value && typeof value === "object") return value;
    } catch { /* storage may be unavailable or malformed */ }
    return {
      owner: "",
      leaseUntil: 0,
      armed: false,
      resumePending: false,
      runObserved: false,
      lastResumeAt: 0,
      lastTaskEventId: "",
      retryNotBefore: 0,
    };
  }

  function saveState(conversationId, state) {
    state.owner = owner;
    state.leaseUntil = Date.now() + leaseDurationMs;
    try { localStorage.setItem(stateKey(conversationId), JSON.stringify(state)); } catch { /* best effort */ }
  }

  function claimState(conversationId) {
    const state = readState(conversationId);
    if (state.owner && state.owner !== owner && Number(state.leaseUntil) > Date.now()) return null;
    saveState(conversationId, state);
    return readState(conversationId).owner === owner ? state : null;
  }

  function clearState(conversationId) {
    const state = readState(conversationId);
    if (!state.owner || state.owner === owner || Number(state.leaseUntil) <= Date.now()) {
      try { localStorage.removeItem(stateKey(conversationId)); } catch { /* best effort */ }
    }
  }

  function saveWatchlist() {
    try { localStorage.setItem(watchlistKey, JSON.stringify([...monitored.keys()])); } catch { /* best effort */ }
  }

  function startMonitoring(conversationId) {
    if (!/^[0-9a-f-]{36}$/i.test(conversationId) || monitored.has(conversationId)) return;
    const currentGeneration = ++nextGeneration;
    monitored.set(conversationId, currentGeneration);
    saveWatchlist();
    schedule(conversationId, currentGeneration, 1000);
  }

  function stopMonitoring(conversationId) {
    const timer = monitorTimers.get(conversationId);
    if (timer) clearTimeout(timer);
    monitorTimers.delete(conversationId);
    monitored.delete(conversationId);
    saveWatchlist();
  }

  function isTaskTrackerObservation(event) {
    return event?.kind === "ObservationEvent" &&
      event.observation?.kind === "TaskTrackerObservation" &&
      Array.isArray(event.observation.task_list);
  }

  async function latestTaskList(conversationId, leafEventId) {
    let pageId = typeof leafEventId === "string" ? leafEventId : "";
    const seen = new Set();
    for (let pageNumber = 0; pageNumber < maxEventPages; pageNumber += 1) {
      const params = new URLSearchParams({
        limit: "100",
        kind: "ObservationEvent",
        sort_order: "TIMESTAMP_DESC",
      });
      if (pageId) params.set("page_id", pageId);
      const page = await apiRequest(
        `/api/conversations/${encodeURIComponent(conversationId)}/events/search?${params}`,
      );
      for (const event of Array.isArray(page.items) ? page.items : []) {
        if (!event?.id || seen.has(event.id)) continue;
        seen.add(event.id);
        if (isTaskTrackerObservation(event)) {
          return { eventId: event.id, tasks: event.observation.task_list };
        }
      }
      if (!page.next_page_id || seen.has(page.next_page_id)) break;
      pageId = page.next_page_id;
    }
    return null;
  }

  function tasksAreComplete(tasks) {
    return Array.isArray(tasks) && tasks.every((task) =>
      ["done", "complete", "completed"].includes(String(task?.status || "todo").toLowerCase()),
    );
  }

  function schedule(conversationId, currentGeneration, waitMs = pollIntervalMs) {
    if (monitored.get(conversationId) !== currentGeneration) return;
    const previousTimer = monitorTimers.get(conversationId);
    if (previousTimer) clearTimeout(previousTimer);
    monitorTimers.set(
      conversationId,
      setTimeout(() => monitor(conversationId, currentGeneration), waitMs),
    );
  }

  async function startRun(conversationId, state) {
    try {
      await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}/run`, { method: "POST" });
    } catch (error) {
      if (error.status === 409) {
        state.resumePending = false;
        state.runObserved = true;
      }
      console.warn("OpenHands task-resume: could not restart the pending run.", error.message);
    }
    state.lastResumeAt = Date.now();
    saveState(conversationId, state);
  }

  async function sendResumeMessage(conversationId, taskState, state) {
    state.armed = true;
    state.resumePending = true;
    state.runObserved = false;
    state.lastResumeAt = Date.now();
    state.lastTaskEventId = taskState.eventId;
    state.retryNotBefore = 0;
    saveState(conversationId, state);

    try {
      await apiRequest(`/api/conversations/${encodeURIComponent(conversationId)}/events`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          role: "user",
          content: [{ type: "text", text: resumeMessage }],
          run: true,
        }),
      });
      console.info("OpenHands task-resume: resumed an unfinished task list.", conversationId);
    } catch (error) {
      if (error.status === 409) {
        // The API rejected the message because the run is active; it was not saved.
        state.resumePending = false;
        state.runObserved = true;
      } else if (error.status === 429) {
        // The API saves the message before reporting that run startup was throttled.
        await startRun(conversationId, state);
      } else if (error.status && error.status < 500) {
        state.resumePending = false;
        state.retryNotBefore = Date.now() + retryRunAfterMs;
      }
      console.warn("OpenHands task-resume: automatic resume request did not complete.", error.message);
      saveState(conversationId, state);
    }
  }

  async function monitor(conversationId, currentGeneration) {
    if (activeLoops.has(conversationId) || monitored.get(conversationId) !== currentGeneration) return;
    monitorTimers.delete(conversationId);
    activeLoops.add(conversationId);
    try {
      const state = claimState(conversationId);
      if (!state) {
        schedule(conversationId, currentGeneration, pollIntervalMs * 2);
        return;
      }

      const conversation = await apiRequest(
        `/api/conversations/${encodeURIComponent(conversationId)}`,
      );
      const taskState = await latestTaskList(conversationId, conversation.leaf_event_id);
      const status = conversation.execution_status;

      if (taskState && tasksAreComplete(taskState.tasks)) {
        clearState(conversationId);
        stopMonitoring(conversationId);
        return;
      }

      if (status === "running") {
        state.armed = true;
        state.resumePending = false;
        state.runObserved = true;
        saveState(conversationId, state);
        schedule(conversationId, currentGeneration);
        return;
      }

      if (status === "waiting_for_confirmation" || status === "deleting") {
        state.armed = true;
        saveState(conversationId, state);
        schedule(conversationId, currentGeneration, pollIntervalMs * 2);
        return;
      }

      if (!taskState || !taskState.tasks.length) {
        saveState(conversationId, state);
        if (conversationId !== activeId && status !== "running" && status !== "waiting_for_confirmation") {
          stopMonitoring(conversationId);
          return;
        }
        schedule(conversationId, currentGeneration, pollIntervalMs * 2);
        return;
      }

      if (state.resumePending && !state.runObserved &&
          state.lastTaskEventId && taskState.eventId !== state.lastTaskEventId) {
        state.runObserved = true;
      }

      if (state.resumePending && !state.runObserved) {
        if (Date.now() - Number(state.lastResumeAt || 0) >= retryRunAfterMs) {
          await startRun(conversationId, state);
        }
        schedule(conversationId, currentGeneration);
        return;
      }

      // The previous run stopped while at least one tracked task remained open.
      state.resumePending = false;
      state.runObserved = false;
      if (Date.now() < Number(state.retryNotBefore || 0)) {
        saveState(conversationId, state);
        schedule(conversationId, currentGeneration);
        return;
      }
      await sendResumeMessage(conversationId, taskState, state);
      schedule(conversationId, currentGeneration);
    } catch (error) {
      console.warn("OpenHands task-resume: could not inspect this conversation.", error.message);
      schedule(conversationId, currentGeneration, pollIntervalMs * 2);
    } finally {
      activeLoops.delete(conversationId);
    }
  }

  function watchConversation() {
    const nextId = activeConversationId();
    if (nextId === activeId) return;
    activeId = nextId;
    if (activeId) startMonitoring(activeId);
  }

  new MutationObserver(watchConversation).observe(document.documentElement, {
    childList: true,
    subtree: true,
  });
  window.addEventListener("popstate", watchConversation);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      for (const [conversationId, currentGeneration] of monitored) {
        schedule(conversationId, currentGeneration, 250);
      }
    }
  });
  try {
    const watchlist = JSON.parse(localStorage.getItem(watchlistKey) || "[]");
    if (Array.isArray(watchlist)) watchlist.forEach(startMonitoring);
  } catch { /* a malformed watchlist does not prevent normal Canvas use */ }
  setInterval(watchConversation, 1000);
  watchConversation();
})();
