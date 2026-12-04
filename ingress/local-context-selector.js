(() => {
  "use strict";
  const originalFetch = window.fetch.bind(window);
  const storagePrefix = "localllm-context-v1:";
  let config;
  const ready = originalFetch("/local-contexts.json", { cache: "no-store" })
    .then((response) => response.ok ? response.json() : null)
    .then((value) => {
      if (!value || !Array.isArray(value.contexts) || !value.models) return;
      config = value;
      refresh();
    }).catch(() => {});

  function read(key) {
    try { return localStorage.getItem(storagePrefix + key); } catch { return null; }
  }
  function write(key, value) {
    try { localStorage.setItem(storagePrefix + key, String(value)); } catch { /* Private browsing. */ }
  }
  function chatId() {
    return window.location.pathname.match(/^\/c\/([^/]+)/)?.[1] || "";
  }
  function selectedContext(id = chatId()) {
    const stored = read(id || "new");
    const size = Number(stored || config.default_context);
    return config.contexts.includes(size) ? size : config.default_context;
  }

  // Route each request through the selected server preset. Open WebUI retains
  // the original catalog model in the chat, so its model picker stays compact.
  window.fetch = async function (input, init) {
    const url = new URL(input instanceof Request ? input.url : input, window.location.href);
    if (url.origin !== window.location.origin) return originalFetch(input, init);
    const completion = /^\/(?:api\/(?:v1\/)?|openai\/)chat\/completions\/?$/.test(url.pathname);
    if (!completion) return originalFetch(input, init);
    await ready;
    if (!config) return originalFetch(input, init);

    if (completion) {
      const request = new Request(input, init);
      if (request.method !== "POST") return originalFetch(request);
      let payload;
      try { payload = await request.clone().json(); } catch { return originalFetch(request); }
      const model = config.models[payload.model];
      if (!model) return originalFetch(request);
      const id = payload.chat_id || payload.metadata?.chat_id || chatId();
      // A new chat gets its ID just before its first completion request.
      if (id && !chatId() && read(id) === null) write(id, selectedContext(""));
      const size = selectedContext(id);
      payload.params ||= {};
      payload.params.custom_params ||= {};
      payload.params.custom_params.extra_body = {
        ...payload.params.custom_params.extra_body, local_context_size: size,
      };
      const response = await originalFetch(new Request(request, { body: JSON.stringify(payload) }));
      // Current Open WebUI creates the chat on the server and returns its ID
      // with the background task, after the first completion is submitted.
      if (response.ok && response.headers.get("content-type")?.includes("application/json")) {
        try {
          const result = await response.clone().json();
          if (result.chat_id) { write(result.chat_id, size); refresh(); }
        } catch { /* Preserve the original response even if it is not JSON. */ }
      }
      return response;
    }
  };

  function refresh() {
    if (!config) return;
    const editor = document.querySelector("#chat-input, #message-input textarea, textarea[placeholder]");
    let control = document.getElementById("local-context-control");
    if (!editor) {
      control?.remove();
      return;
    }
    const container = editor.closest("form") || editor.closest("#message-input") || editor.parentElement?.parentElement;
    if (!container) return;
    if (!control) {
      control = document.createElement("div");
      control.id = "local-context-control";
      control.style.cssText = "display:flex;align-items:center;gap:0.5rem;padding:0.4rem 0.8rem;font-size:0.75rem;line-height:1.5;";
      const label = document.createElement("label");
      label.htmlFor = "local-context-size";
      label.textContent = "Context";
      const select = document.createElement("select");
      select.id = "local-context-size";
      select.title = "Smaller windows use less memory. A change applies to your next message and may reload the model. Start a new chat if its history exceeds the chosen window.";
      select.style.cssText = "color:inherit;background:transparent;border:1px solid #8886;border-radius:0.5rem;padding:0.2rem 0.4rem;max-width:12rem;";
      for (const size of config.contexts) {
        const option = document.createElement("option");
        option.value = String(size);
        const short = size === 100000 ? "100k" : `${Math.round(size / 1024)}k`;
        option.textContent = `${short}${size === config.default_context ? " (default)" : ""}`;
        option.title = `${size.toLocaleString()} tokens`;
        option.style.cssText = "color:CanvasText;background:Canvas;";
        select.append(option);
      }
      select.disabled = config.contexts.length < 2;
      select.addEventListener("change", () => {
        write(chatId() || "new", select.value);
        write("new", select.value);
      });
      control.append(label, select);
      container.prepend(control);
    } else if (!container.contains(control)) {
      container.prepend(control);
    }
    const select = control.querySelector("select");
    const value = String(selectedContext());
    if (select.value !== value) select.value = value;
  }

  let scheduled = false;
  const schedule = () => {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => { scheduled = false; refresh(); });
  };
  const observe = () => {
    new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
    window.addEventListener("popstate", schedule);
    window.addEventListener("storage", schedule);
    schedule();
  };
  if (document.body) observe();
  else document.addEventListener("DOMContentLoaded", observe, { once: true });
})();
