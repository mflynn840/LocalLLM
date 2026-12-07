import assert from "node:assert/strict";
import { createServer, request as httpRequest } from "node:http";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { applySessionKeyPolicy, isLoopbackHost } from "../../../services/openhands/bind-host.mjs";
import { startStaticServer } from "../../../services/openhands/static-server.mjs";

async function listen(server) {
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  return server.address().port;
}

async function close(server) {
  if (!server.listening) return;
  await new Promise((resolve) => server.close(resolve));
  server.closeAllConnections?.();
}

function rawGet(port, requestPath) {
  return new Promise((resolve, reject) => {
    const req = httpRequest({ host: "127.0.0.1", port, path: requestPath, method: "GET" }, (res) => {
      const chunks = [];
      res.on("data", (chunk) => chunks.push(chunk));
      res.on("end", () => resolve({
        status: res.statusCode,
        headers: res.headers,
        body: Buffer.concat(chunks).toString("utf8"),
      }));
    });
    req.on("error", reject);
    req.end();
  });
}

async function staticFixture(t, { basePath = "/", routes = {}, sessionApiKey = null } = {}) {
  const dir = await mkdtemp(path.join(os.tmpdir(), "openhands-static-"));
  await mkdir(path.join(dir, "assets"));
  await writeFile(path.join(dir, "index.html"), "<!doctype html><html><head></head><body>canvas</body></html>");
  await writeFile(path.join(dir, "assets", "app.js"), "console.log('asset');");
  const server = await startStaticServer({
    port: 0,
    host: "127.0.0.1",
    dir,
    routes,
    rejectPrefixes: ["/disabled"],
    noReferrerPrefixes: ["/editor"],
    sessionApiKey,
    authRequired: false,
    allowLanSessionKey: false,
    runtimeServicesInfo: null,
    lockToCloud: null,
    basePath,
    vscodeBasePath: null,
    disableTelemetry: false,
  });
  t.after(async () => {
    await close(server);
    await rm(dir, { recursive: true, force: true });
  });
  return { port: server.address().port, server };
}

test("serves base paths, injects session keys without caching, and sets asset headers", async (t) => {
  const { port } = await staticFixture(t, { basePath: "/canvas", sessionApiKey: "test-session-key" });

  const root = await rawGet(port, "/");
  assert.equal(root.status, 308);
  assert.equal(root.headers.location, "/canvas/");

  const page = await rawGet(port, "/canvas/");
  assert.equal(page.status, 200);
  assert.equal(page.headers["cache-control"], "no-store");
  assert.match(page.body, /__AGENT_CANVAS_SESSION_API_KEY__="test-session-key"/);

  const asset = await rawGet(port, "/canvas/assets/app.js");
  assert.equal(asset.status, 200);
  assert.match(asset.headers["content-type"], /javascript/);
  assert.equal(asset.headers["cache-control"], "public, max-age=31536000, immutable");
});

test("rejects encoded traversal, out-of-mount paths, and disabled prefixes", async (t) => {
  const { port } = await staticFixture(t, { basePath: "/canvas" });
  const traversal = await rawGet(port, "/canvas/%2e%2e/%2e%2e/etc/passwd");
  assert.notEqual(traversal.status, 200);
  assert.doesNotMatch(traversal.body, /root:x:0:0/);

  const outside = await rawGet(port, "/other/route");
  assert.equal(outside.status, 404);

  const disabled = await rawGet(port, "/disabled/admin");
  assert.equal(disabled.status, 503);
});

test("proxies configured prefixes and removes the Referer for editor routes", async (t) => {
  const backend = createServer((req, res) => {
    res.writeHead(200, { "Content-Type": "text/plain" });
    res.end(`backend:${req.url}`);
  });
  const backendPort = await listen(backend);
  t.after(() => close(backend));
  const { port } = await staticFixture(t, {
    routes: {
      "/api": `http://127.0.0.1:${backendPort}`,
      "/editor": `http://127.0.0.1:${backendPort}`,
    },
  });

  const api = await rawGet(port, "/api/health");
  assert.equal(api.status, 200);
  assert.equal(api.body, "backend:/api/health");

  const editor = await rawGet(port, "/editor/health");
  assert.equal(editor.status, 200);
  assert.equal(editor.headers["referrer-policy"], "no-referrer");
});

test("session-key policy keeps LAN binds authenticated and does not inject the key", () => {
  assert.equal(isLoopbackHost("127.0.0.9"), true);
  assert.equal(isLoopbackHost("[::1]"), true);
  assert.equal(isLoopbackHost("0.0.0.0"), false);

  assert.deepEqual(applySessionKeyPolicy({
    host: "0.0.0.0",
    sessionApiKey: "secret",
  }), {
    sessionApiKey: null,
    authRequired: true,
  });
  assert.deepEqual(applySessionKeyPolicy({
    host: "0.0.0.0",
    sessionApiKey: "secret",
    allowLanSessionKey: true,
  }), {
    sessionApiKey: "secret",
    authRequired: false,
  });
});
