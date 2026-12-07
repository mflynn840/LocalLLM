import http from "node:http";
import https from "node:https";
import { URL } from "node:url";

const transports = { "http:": http, "https:": https };

function requestPath(value) {
  try {
    return new URL(value || "/", "http://localhost").pathname;
  } catch {
    return "/";
  }
}

export function matchesPathPrefix(value, prefix) {
  const pathname = requestPath(value);
  const normalized = String(prefix || "/").replace(/\/+$/, "") || "/";
  return normalized === "/" || pathname === normalized || pathname.startsWith(`${normalized}/`);
}

export function createRouter(routes = {}) {
  const ordered = Object.entries(routes).sort(([left], [right]) => right.length - left.length);
  return (value) => ordered.find(([prefix]) => matchesPathPrefix(value, prefix))?.[1] ?? null;
}

export function isServerInfoRequest(req) {
  return requestPath(req?.url) === "/server_info";
}

function upstreamTarget(req, backend) {
  const target = new URL(backend);
  const requestUrl = new URL(req.url || "/", "http://localhost");
  const basePath = target.pathname.replace(/\/+$/, "");
  target.pathname = `${basePath}${requestUrl.pathname}` || "/";
  target.search = requestUrl.search;
  target.hash = "";
  return target;
}

function requestOptions(req, target) {
  return {
    protocol: target.protocol,
    hostname: target.hostname.replace(/^\[|\]$/g, ""),
    port: target.port || undefined,
    method: req.method || "GET",
    path: `${target.pathname}${target.search}`,
    headers: { ...req.headers, host: target.host },
  };
}

function sendBadGateway(res) {
  if (res.headersSent) {
    res.destroy();
    return;
  }
  res.writeHead(502, { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" });
  res.end("Upstream service unavailable");
}

export function proxyServerInfoRequest(req, res, backend, runtimeServicesInfo) {
  const target = upstreamTarget(req, backend);
  const transport = transports[target.protocol];
  if (!transport) {
    sendBadGateway(res);
    return;
  }
  const upstream = transport.request(requestOptions(req, target), (response) => {
    const chunks = [];
    response.on("data", (chunk) => chunks.push(chunk));
    response.on("end", () => {
      const raw = Buffer.concat(chunks);
      let output = raw;
      try {
        const payload = JSON.parse(raw.toString("utf8"));
        if (payload && typeof payload === "object" && !Array.isArray(payload)) {
          const services = typeof runtimeServicesInfo === "string"
            ? JSON.parse(runtimeServicesInfo)
            : runtimeServicesInfo;
          payload.runtime_services = services;
          output = Buffer.from(JSON.stringify(payload));
        }
      } catch {
        // Keep a non-JSON or invalid runtime-service response byte-for-byte.
      }
      const headers = { ...response.headers };
      delete headers["content-length"];
      delete headers["transfer-encoding"];
      headers["content-length"] = String(output.length);
      res.writeHead(response.statusCode || 502, headers);
      res.end(output);
    });
    response.on("error", () => sendBadGateway(res));
  });
  upstream.on("error", () => sendBadGateway(res));
  req.pipe(upstream);
}

export function createProxyHandlers({ label = "proxy" } = {}) {
  return {
    installDiagnostics() {
      return () => {};
    },

    proxyHttp(req, res, backend) {
      let target;
      try {
        target = upstreamTarget(req, backend);
      } catch {
        sendBadGateway(res);
        return;
      }
      const transport = transports[target.protocol];
      if (!transport) {
        sendBadGateway(res);
        return;
      }
      const upstream = transport.request(requestOptions(req, target), (response) => {
        res.writeHead(response.statusCode || 502, response.statusMessage, response.headers);
        response.pipe(res);
      });
      upstream.on("error", (error) => {
        console.error(`${label} upstream request failed: ${error.message}`);
        sendBadGateway(res);
      });
      req.pipe(upstream);
    },

    proxyWebSocket(req, socket, head, backend) {
      let target;
      try {
        target = upstreamTarget(req, backend);
      } catch {
        socket.destroy();
        return;
      }
      const transport = transports[target.protocol];
      if (!transport) {
        socket.destroy();
        return;
      }
      const upstream = transport.request(requestOptions(req, target));
      upstream.on("upgrade", (response, upstreamSocket, upstreamHead) => {
        const status = response.statusCode || 101;
        const reason = response.statusMessage || "Switching Protocols";
        const lines = [`HTTP/1.1 ${status} ${reason}`];
        for (let index = 0; index < response.rawHeaders.length; index += 2) {
          lines.push(`${response.rawHeaders[index]}: ${response.rawHeaders[index + 1]}`);
        }
        socket.write(`${lines.join("\r\n")}\r\n\r\n`);
        if (upstreamHead?.length) socket.write(upstreamHead);
        if (head?.length) upstreamSocket.write(head);
        upstreamSocket.pipe(socket);
        socket.pipe(upstreamSocket);
        socket.on("error", () => upstreamSocket.destroy());
        upstreamSocket.on("error", () => socket.destroy());
      });
      upstream.on("response", (response) => {
        const lines = [`HTTP/1.1 ${response.statusCode || 502} ${response.statusMessage || "Bad Gateway"}`];
        for (const [name, value] of Object.entries(response.headers)) {
          if (Array.isArray(value)) value.forEach((item) => lines.push(`${name}: ${item}`));
          else if (value != null) lines.push(`${name}: ${value}`);
        }
        socket.end(`${lines.join("\r\n")}\r\n\r\n`);
      });
      upstream.on("error", () => socket.destroy());
      upstream.end();
    },
  };
}
