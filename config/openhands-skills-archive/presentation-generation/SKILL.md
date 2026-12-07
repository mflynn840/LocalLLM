---
name: presentation-generation
description: Use for presentation generation; Give each slide one supported claim.
---

Identify audience, message and source evidence. Create a coherent sequence with readable text, consistent visual hierarchy and accessible contrast. Render slides to images and inspect alignment, clipping and legibility; preserve editable source when requested.

## Workflow

1. Identify the UI framework, route/component ownership, supported browsers, viewport range, accessibility requirements, and local test command.
2. Inspect existing tokens, patterns, responsive behavior, loading/error/empty states, and data sources before changing markup.
3. Implement the smallest cohesive change. Verify keyboard navigation, accessible names, focus behavior, and reduced-motion preferences for changed interactions.
4. Run the app in a real browser or configured browser integration; inspect console/network errors and compare screenshots at target viewports.

## Verification and failure modes

A successful build does not verify rendering or interaction. Check narrow widths, long text, empty/loading/error states, keyboard access, and browser console. Avoid brittle selectors, hard-coded sleeps, and screenshots without the viewport/context recorded.
