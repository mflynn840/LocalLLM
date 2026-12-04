---
name: git-workflows
description: Use for git workflows; Inspect status including staged changes.
---

Inspect `git status --short`, the current branch and the relevant diff before making changes. Distinguish staged, unstaged, untracked and ignored files, and preserve pre-existing user work. Check the repository root and any submodules or worktrees before assuming a path is isolated.

For history investigation use bounded `git log`, `git show` and `git blame`; confirm whether a line or behavior was moved before attributing a regression. For parallel edits create a separate worktree on a distinct branch and integrate changes deliberately, checking conflicts and tests afterward.

Stage explicit paths or hunks, inspect `git diff --cached`, and verify that only intended changes are included. Do not use reset, clean, force-push, history rewriting or checkpoint restoration that could discard user work unless specifically authorized. A stash is not an isolated backup of untracked or ignored files unless its options and scope are checked.

When checks are in scope, review the final diff and run project checks appropriate to the change. Report commit or worktree identifiers only if actually created.

## Workflow

1. Reproduce the requested behavior and record the project’s language version, entry point, caller, and nearest tests.
2. Read local conventions and trace data, errors, and resource ownership across the boundary being changed. Keep the patch limited to the intended contract.
3. Add a focused regression test for the reported case and one adjacent boundary. Use the project’s existing formatter, analyzer, and build command.
4. Inspect the complete diff for unintended files, compatibility changes, unsafe defaults, and documentation drift.

## Verification and failure modes

Run the narrow test first, then affected integration checks. Report commands and exit codes. Watch for stale generated code, untested callers, version-specific APIs, and a test that passes without asserting the requested behavior.
