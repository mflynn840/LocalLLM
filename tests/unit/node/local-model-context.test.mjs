import assert from "node:assert/strict";
import test from "node:test";
import { modelContextLimit, modelContextSteps } from "../../../services/openhands/local-model-context.mjs";

test("Qwen4 Heretic context choices stop at 250k while other models follow the server ceiling", () => {
  const settings = { serverContext: "1000000", configuredMax: "1000000" };
  const qwenSteps = modelContextSteps("qwen4-35b-a3b-heretic", settings);
  assert.equal(modelContextLimit("qwen4-35b-a3b-heretic", settings), 250000);
  assert.equal(qwenSteps.at(-1), 250000);
  assert.ok(!qwenSteps.includes(300000));
  assert.equal(modelContextLimit("qwen3-coder-30b-a3b", settings), 1000000);
  assert.equal(modelContextSteps("qwen3-coder-30b-a3b", settings).at(-1), 1000000);
});

test("Qwen4 context choices honor a smaller configured server or model limit", () => {
  assert.equal(modelContextLimit("qwen4-35b-a3b-heretic", {
    serverContext: "196608", configuredMax: "1000000",
  }), 196608);
  assert.equal(modelContextLimit("qwen4-35b-a3b-heretic", {
    serverContext: "1000000", configuredMax: "120000", qwen4Max: "250000",
  }), 120000);
});
