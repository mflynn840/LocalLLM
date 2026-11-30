# Qwen3-Coder-30B-A3B PC vs Jetson

## Setup

- Model: Qwen3-Coder-30B-A3B-Instruct, Q3_K_M. This is the default quant in `config/models.tsv` (not Q5_K_M).
- PC: RTX 5080 / Ryzen 9 9950X3D. PC figures are the earlier matching rows in `measurements.csv`.
- Jetson: AGX Orin 64 GB, llama.cpp CUDA build, all 49 model layers offloaded; 8 CPU threads, flash attention enabled, fit target 1,024. The benchmark used llama.cpp defaults for batch and microbatch (2,048 / 512).
- Short contexts were measured at 100, 1,000, and 10,000 tokens. Prefill is prompt processing; generation is 64 output tokens after the listed context. PC and Jetson used the same arguments, but their llama.cpp revisions differ, so treat the ratio as a practical comparison, not a perfectly controlled same-build benchmark.
- A 100,000-token Jetson prefill was stopped after more than 16 minutes while still GPU-saturated. It produced no completed throughput result; the 100k Jetson generation case was therefore not run. The model's native context is 262,144 tokens, so this was a performance cutoff, not a context limit.

## Throughput

| Context | Prefill PC | Prefill Jetson | PC/Jetson | Generation PC | Generation Jetson | PC/Jetson |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1,848 tok/s | 254 tok/s | 7.3× | 178.6 tok/s | 17.95 tok/s | 10.0× |
| 1,000 | 5,303 tok/s | 481 tok/s | 11.0× | 149.1 tok/s | 17.03 tok/s | 8.8× |
| 10,000 | 3,471 tok/s | 406 tok/s | 8.5× | 93.5 tok/s | 14.35 tok/s | 6.5× |

The earlier PC values are from `benchmarks/results/measurements.csv`; detailed Jetson runs are the per-case JSON files in `jetson-qwen3-coder-30b-a3b/`.

## What it means

- For short requests, the Jetson sustains roughly 17–18 generated tokens/s. That's usable for interactive coding, but the RTX 5080 PC is about 9–10× faster at decoding these short cases.
- With 10k tokens already in context, Jetson generation falls to 14.35 tokens/s; the PC reaches 93.47 tokens/s. Long prompts also take much longer to ingest on Jetson: 406 tok/s at 10k versus 3,471 tok/s on the PC.
- The Jetson did load and run the full Q3_K_M model with CUDA. During the 100k prefill it reached about 99% GPU utilization, used roughly 48 GB of system memory, and reported about 66–69°C GPU temperature. That run's more-than-16-minute duration shows why very long context is impractical for routine use on this device, even though 100k is within the model's advertised context.
- This is a performance comparison, not a quality comparison. Both sides used the same GGUF quant. Power and energy per token were not captured as matched measurements.

## Files

- Plot: `benchmarks/qwen3-coder-30b-a3b-jetson-vs-pc.png`
- Paired values and run status: `benchmarks/results/qwen3-coder-30b-a3b-pc-vs-jetson.csv`
- Jetson raw benchmark JSON and diagnostics: `benchmarks/results/jetson-qwen3-coder-30b-a3b/`
- Plot script: `benchmarks/plot_qwen3_coder_30b_pc_jetson.py`
