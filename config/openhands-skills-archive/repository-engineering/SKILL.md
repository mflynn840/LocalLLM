---
noteId: "c87c2bb2ed3011f18cc4bf548aaf502a"
tags: []
name: "repository-engineering"
description: Use for repository engineering; "Explore a repository and implement maintainable changes with focused verification.".

---

Read repository instructions and inspect Git status before editing. Identify project entry points, manifests, build commands, tests and affected public interfaces using focused searches. Trace the relevant behavior across callers and persisted state, and preserve pre-existing user changes.

Translate the task into observable acceptance criteria and a short plan when needed. Reuse existing extension points, make the smallest coherent change, and handle errors and compatibility at the same boundaries as existing code. Avoid broad rewrites and speculative dependencies.

When verification is authorized, run targeted checks against realistic fixtures, inspect the complete diff and report commands, results and unresolved limitations. If testing is deferred, say which behavior remains unverified.

## Workflow

1. Confirm the task's expected output, constraints, relevant instructions, and authoritative inputs.
2. Inspect the existing implementation and the closest project examples before choosing a technique.
3. Work in small reversible steps and keep each change tied to a user requirement.
4. Verify the result with the narrowest reliable project check and review all touched files.

## Verification and failure modes

Report observed results and remaining uncertainty. Check edge cases, compatibility, and accidental scope changes. Do not claim a command, tool, device, or external service worked unless its result was observed.
