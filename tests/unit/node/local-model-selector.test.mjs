import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const { initialModelChoice } = require("../../../services/openhands/frontend/local-model-selector.js");

const models = [
  {
    alias: "qwen3-coder-30b-a3b",
    quant: "Q3_K_M",
    quantizations: [{ quant: "Q3_K_M", downloaded: true, routed: false }],
  },
  {
    alias: "qwen4-35b-a3b-heretic",
    quant: "Q4_K_M",
    quantizations: [
      { quant: "Q4_K_M", downloaded: true, routed: true },
      { quant: "IQ4_XS", downloaded: true, routed: false },
    ],
  },
];

test("a stale saved model falls back to the routed Qwen4 default", () => {
  const selected = initialModelChoice(models, {
    savedAlias: "qwen3-coder-30b-a3b",
    savedQuant: "Q3_K_M",
    defaultAlias: "qwen4-35b-a3b-heretic",
  });
  assert.equal(selected.model.alias, "qwen4-35b-a3b-heretic");
  assert.equal(selected.choice.quant, "Q4_K_M");
});

test("a saved routed choice wins and no unrouted model is selectable", () => {
  const selected = initialModelChoice(models, {
    savedAlias: "qwen4-35b-a3b-heretic",
    savedQuant: "Q4_K_M",
    defaultAlias: "qwen4-35b-a3b-heretic",
  });
  assert.equal(selected.choice.quant, "Q4_K_M");
  assert.equal(initialModelChoice(models.slice(0, 1), {
    savedAlias: "qwen3-coder-30b-a3b",
    savedQuant: "Q3_K_M",
    defaultAlias: "qwen3-coder-30b-a3b",
  }), null);
});
