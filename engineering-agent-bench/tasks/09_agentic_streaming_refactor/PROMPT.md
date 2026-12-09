# Task: Refactor a Broken Streaming Pipeline

Set up and verify the environment before editing. Investigate the package under `src/streaming_pipeline` as a real multi-file change: repair chunk production, batch merge behavior, and bounded history without changing the supported API. Use terminal tools to map call sites and test the complete flow. Add regression tests under `tests/`, then write `reports/design_report.md` with the initial reproduction, changes by module, invariants, commands run, and remaining risks. Do not silence failures, change public tests, or hard-code the checked inputs.
