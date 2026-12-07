export const QWEN4_HERETIC_ALIAS = "qwen4-35b-a3b-heretic";
export const DEFAULT_QWEN4_CONTEXT_MAX = 250000;

export const LOCAL_MODEL_CONTEXT_STEPS = [
  16384, 32768, 49152, 65536, 81920, 98304, 100000,
  131072, 163840, 196608, 200000, 229376, 245760, 250000,
  300000, 350000, 400000, 450000, 500000, 550000, 600000, 650000,
  700000, 750000, 800000, 850000, 900000, 950000, 1000000,
];

function positiveInteger(value, fallback) {
  const parsed = Number.parseInt(String(value), 10);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

export function modelContextLimit(alias, {
  serverContext = process.env.CONTEXT_SIZE || "1000000",
  configuredMax = process.env.OPENHANDS_MODEL_CONTEXT_MAX || serverContext,
  qwen4Max = process.env.OPENHANDS_QWEN4_CONTEXT_MAX || String(DEFAULT_QWEN4_CONTEXT_MAX),
} = {}) {
  const serverLimit = Math.max(8192, positiveInteger(serverContext, 1000000));
  const configuredLimit = Math.max(8192, positiveInteger(configuredMax, serverLimit));
  let limit = Math.min(serverLimit, configuredLimit);
  if (alias === QWEN4_HERETIC_ALIAS) {
    limit = Math.min(limit, Math.max(8192, positiveInteger(qwen4Max, DEFAULT_QWEN4_CONTEXT_MAX)));
  }
  return limit;
}

export function modelContextSteps(alias, options = {}) {
  const limit = modelContextLimit(alias, options);
  const steps = LOCAL_MODEL_CONTEXT_STEPS.filter((value) => value <= limit);
  if (!steps.includes(limit)) steps.push(limit);
  return steps.sort((a, b) => a - b);
}

export function normalizeModelContextSelection(alias, value, {
  outputReserveTokens = process.env.OPENHANDS_OUTPUT_RESERVE_TOKENS || "4096",
} = {}) {
  const requested = Number(value);
  if (!Number.isSafeInteger(requested)) return null;
  const contexts = modelContextSteps(alias);
  if (contexts.includes(requested)) return requested;

  const outputReserve = Number(outputReserveTokens);
  if (!Number.isSafeInteger(outputReserve) || outputReserve < 1) return null;
  return contexts.find((context) => (
    context - Math.min(outputReserve, Math.floor(context / 2)) === requested
  )) ?? null;
}
