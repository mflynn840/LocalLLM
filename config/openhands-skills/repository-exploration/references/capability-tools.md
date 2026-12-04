---
noteId: "cd321900ed3811f18cc4bf548aaf502a"
tags: []

---

# Local capability helpers

These commands are opt-in and read the selected project only. Start with
`openhands-cap --help`; if the wrapper is unavailable, run
`python3 services/openhands/openhands_capabilities.py --help` from the checkout.

- `tree ROOT --limit N` summarizes source layout without reading file contents.
- `deps ROOT` builds a static Python import graph and reports candidate cycles.
- `complexity ROOT` ranks Python functions by an AST decision-count estimate.
- `duplicates ROOT` finds exact duplicate Python functions and classes.
- `diff ROOT` summarizes tracked changes and runs `git diff --check`.
- `environment PACKAGE...` reports versions and package availability without
  printing environment variable values.
- `logs PATH --limit N` reports bounded warning and error excerpts.

These are deterministic approximations. Inspect their notes and follow up with
the project’s language-aware tools when their limits matter. No command runs
automatically when this skill is loaded.
