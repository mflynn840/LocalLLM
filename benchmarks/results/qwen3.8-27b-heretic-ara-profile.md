---
noteId: "f1aed6e0ed2b11f18cc4bf548aaf502a"
tags: []

---

# Qwen3.8-27B Heretic ARA Q4_K_M

Measured on an RTX 5080 (16 GB VRAM) with one request slot. The profile sends one short prompt and one long generated-text prompt near the selected context limit. These are single-run results, so expect normal run-to-run variation.

| Backend / settings | Context slot | Long prompt tokens | Prefill (tok/s) | Decode (tok/s) | Result |
|---|---:|---:|---:|---:|---|
| llama.cpp, F16 KV reference | 50,176 | 49,599 | 684 | 3.83 | Runs |
| llama.cpp, Q8_0 K/V, 1,024 MiB fit target | 50,176 | 47,551 | 759 | 2.71 | Runs; selected configuration |
| llama.cpp, Q8_0 K/V, 512 MiB fit target | 50,176 | 47,551 | 769 | 1.44 | Slightly faster prefill, slower overall |
| llama.cpp, Q4_0 K/V | 50,176 | 47,551 | 910 | 0.87 | Fastest prefill, much slower decode |
| llama.cpp, Q8_0 K/V, 1,024 MiB fit target | 100,352 | 95,051 | 349 | 2.47 | Runs; selected default context |
| Basalt 0.6.0 | 50,176 / 100,352 | — | — | — | Converter rejected the dense GGUF (`the model has no expert tensors`); no Q4_K_M pack was produced |
| Strata 0.2.20 | 50,176 / 100,352 | — | — | — | This checkout permits Flash Next IQ3_XXS only; its pinned engine does not accept this dense Qwen3.8 model |

The selected llama.cpp profile keeps Flash Attention enabled, one parallel slot, automatic GPU fitting, an automatic fit target of 1,024 MiB, and Q8_0 for both K and V cache. Q4_0 improved prompt ingestion but cut decode speed; the 512 MiB fit target also reduced decode speed. Q8_0 gave the best measured end-to-end result at 50k and is the tested configuration at 100k.

Raw measurements are in the adjacent `qwen3.8-27b-heretic-ara-Q4_K_M-cuda-*.json` files. Heretic ARA currently runs through llama.cpp in this stack. Basalt documents Qwen3.8-27B packs built from a separate NVFP4 checkpoint; that is not the downloaded Heretic Q4_K_M GGUF. Strata's supported Qwen3.8 path in this stack is Flash Next, not the dense 27B GGUF.

Backend references: [Basalt's Qwen3.8-27B pack guide](https://github.com/jesdga95/basalt/blob/main/docs/models/qwen38-27b.md) and [Strata's dense Qwen3.5/3.8 architecture support issue](https://github.com/Niko1221/Strata/issues/4843).
