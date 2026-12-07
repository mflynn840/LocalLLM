---
name: static-analysis
description: Use for static analysis; Load the repository checker configuration.
---

Identify the configured checker and project version, then reproduce the exact diagnostic on the affected target. Trace types or control flow to distinguish defects from false positives. Prefer correcting the cause; suppress only a specific justified diagnostic with a documented reason.

## Workflow

1. Identify the project's configured analyzer and exact version from its manifest or CI workflow. Prefer it over an approximate custom checker.
2. Run the existing command with the repository's configuration and capture file, rule, and line for each finding.
3. Group repeated findings by root cause, fix a small representative case, and rerun the same analyzer before applying a safe pattern broadly.
4. Use `openhands-cap complexity .` only as a quick Python triage list; it estimates decision counts and is not a substitute for Ruff, Radon, or a language-specific analyzer.

## Verification and failure modes

Separate new findings from baseline debt and verify exit status. Avoid weakening rules or suppressing a finding without a local justification and regression check. Static analysis cannot prove runtime behavior or security.

## Resources

Use the bounded shared helpers described in [capability-tools.md](../repository-exploration/references/capability-tools.md). Invoke only the command relevant to the current task; scripts never run on skill load.
