---
name: html-report-generation
description: Use for html report generation; Escape source data and embed required assets.
---

Identify data sources, required sections and expected delivery environment. Escape untrusted data, choose accessible semantic markup and ensure referenced assets are available in the delivered artifact. Open the output at representative sizes and independently verify totals and links.

## Workflow

1. Identify the UI framework, route/component ownership, supported browsers, viewport range, accessibility requirements, and local test command.
2. Inspect existing tokens, patterns, responsive behavior, loading/error/empty states, and data sources before changing markup.
3. Implement the smallest cohesive change. Verify keyboard navigation, accessible names, focus behavior, and reduced-motion preferences for changed interactions.
4. Run the app in a real browser or configured browser integration; inspect console/network errors and compare screenshots at target viewports.

## Verification and failure modes

A successful build does not verify rendering or interaction. Check narrow widths, long text, empty/loading/error states, keyboard access, and browser console. Avoid brittle selectors, hard-coded sleeps, and screenshots without the viewport/context recorded.
