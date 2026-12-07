/**
 * MARS browser tunneling is not part of the LocalLLM deployment. Keep the
 * static server importable in ordinary installs and fail clearly if somebody
 * explicitly enables an unavailable bridge.
 */
export function mountMarsWebBridge() {
  const enabled = ["1", "true", "yes"].includes(
    String(process.env.MARS_WEB || "").trim().toLowerCase(),
  );
  if (enabled) {
    throw new Error("MARS_WEB is enabled, but the MARS tunnel bridge is not bundled in LocalLLM.");
  }
  return null;
}
