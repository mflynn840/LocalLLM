import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "../../..");
const assets = new Map([
  ["/canvas/local-model-selector.js", resolve(root, "services/openhands/frontend/local-model-selector.js")],
  ["/canvas/local-execution-mode.js", resolve(root, "services/openhands/frontend/local-execution-mode.js")],
  ["/canvas/local-execution-mode.css", resolve(root, "services/openhands/frontend/local-execution-mode.css")],
]);

const page = `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>OpenHands</title>
    <style>
      html, body { min-height: 100%; margin: 0; }
      body { min-height: 100vh; }
      main { position: fixed; left: 1rem; bottom: 5rem; z-index: 1; }
    </style>
    <link rel="stylesheet" href="/canvas/local-execution-mode.css">
    <script defer src="/canvas/local-execution-mode.js"></script>
    <script defer src="/canvas/local-model-selector.js"></script>
  </head>
  <body>
    <header><h1>OpenHands</h1></header>
    <main>
      <section data-testid="chat-input-actions" aria-label="Chat actions">
        <button type="button" data-testid="chat-input-llm-profile">Default profile</button>
        <button type="button" aria-label="Attach a file">Attach</button>
      </section>
      <section data-testid="native-workspace-picker" hidden>
        <button type="button" data-testid="add-workspaces-button">+ Add Workspace</button>
        <div data-testid="folder-browser-modal" hidden>
          <span data-testid="folder-browser-current-path">/home/michael/AI/LocalLLM/NewProject</span>
          <button type="button" data-testid="folder-browser-cancel">Cancel</button>
          <button type="button" data-testid="folder-browser-use">Add this directory</button>
        </div>
      </section>
      <textarea aria-label="Message" placeholder="Ask OpenHands to do something"></textarea>
    </main>
    <script>
      if (location.pathname === '/canvas/' || location.pathname === '/canvas') {
        const nativePicker = document.querySelector('[data-testid="native-workspace-picker"]');
        const addButton = nativePicker.querySelector('[data-testid="add-workspaces-button"]');
        const folderModal = nativePicker.querySelector('[data-testid="folder-browser-modal"]');
        const folderUse = nativePicker.querySelector('[data-testid="folder-browser-use"]');
        const folderCancel = nativePicker.querySelector('[data-testid="folder-browser-cancel"]');
        nativePicker.hidden = false;
        addButton.addEventListener('click', () => { folderModal.hidden = false; });
        folderUse.addEventListener('click', () => {
          fetch('/api/workspaces', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ workspaces: [{ id: 'new-project', name: 'NewProject', path: '/home/michael/AI/LocalLLM/NewProject' }] }) });
          folderModal.hidden = true;
        });
        folderCancel.addEventListener('click', () => { folderModal.hidden = true; });
      }
      window.replaceChatActions = () => {
        const current = document.querySelector('[data-testid="chat-input-actions"]');
        const replacement = document.createElement('section');
        replacement.dataset.testid = 'chat-input-actions';
        replacement.setAttribute('aria-label', 'Chat actions');
        replacement.innerHTML = '<button type="button" data-testid="chat-input-llm-profile">Default profile</button><button type="button" aria-label="Attach a file">Attach</button>';
        current.replaceWith(replacement);
      };
    </script>
  </body>
</html>`;

const server = createServer(async (request, response) => {
  const pathname = new URL(request.url || "/", "http://localhost").pathname;
  if (pathname === "/canvas" || pathname === "/canvas/" || /^\/canvas\/conversations\/[0-9a-f-]+\/?$/i.test(pathname)) {
    response.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" });
    response.end(page);
    return;
  }
  const asset = assets.get(pathname);
  if (asset) {
    response.writeHead(200, {
      "Content-Type": pathname.endsWith(".css") ? "text/css; charset=utf-8" : "text/javascript; charset=utf-8",
      "Cache-Control": "no-store",
    });
    response.end(await readFile(asset));
    return;
  }
  if (pathname === "/canvas/local-models/events") {
    response.writeHead(200, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      "Connection": "keep-alive",
    });
    response.write(`event: download_progress\ndata: ${JSON.stringify({ model: "openhands-llama-3.1-8b-qQ4_K_M-ctx32768", data: { progress: { weights: { done: 75, total: 100 } } } })}\n\n`);
    setTimeout(() => {
      response.end(`event: download_finished\ndata: ${JSON.stringify({ model: "openhands-llama-3.1-8b-qQ4_K_M-ctx32768" })}\n\n`);
    }, 1500);
    return;
  }
  response.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
  response.end("Not found");
});

server.listen(4179, "127.0.0.1");
