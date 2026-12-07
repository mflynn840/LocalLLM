import { isIP } from "node:net";

export const DEFAULT_BIND_HOST = "127.0.0.1";

export function isLoopbackHost(host) {
  if (typeof host !== "string") return false;
  const normalized = host.trim().toLowerCase().replace(/^\[|\]$/g, "");
  if (!normalized) return false;
  if (normalized === "localhost" || normalized.endsWith(".localhost")) return true;

  const version = isIP(normalized);
  if (version === 4) return normalized.split(".")[0] === "127";
  if (version === 6) {
    return normalized === "::1" || /^::ffff:127(?:\.\d{1,3}){3}$/.test(normalized);
  }
  return false;
}

export function applySessionKeyPolicy({
  host,
  sessionApiKey = null,
  authRequired = false,
  allowLanSessionKey = false,
}) {
  const loopback = isLoopbackHost(host);
  const permitKey = loopback || Boolean(allowLanSessionKey);

  return {
    sessionApiKey: permitKey ? sessionApiKey : null,
    authRequired: Boolean(authRequired || (!loopback && !allowLanSessionKey)),
  };
}
