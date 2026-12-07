---
noteId: be8b0bc1ed3111f18cc4bf548aaf502a
tags: []
name: svg-generation
description: Use for svg generation; Define viewBox and coordinate system.
---

Define dimensions, viewBox, coordinate system and accessible title or description. Use editable vector elements and consistent styles, then render at intended sizes to inspect clipping, stroke width and text. Preserve source and avoid embedded external assets unless requested.

## Workflow

1. Identify the UI framework, route/component ownership, supported browsers, viewport range, accessibility requirements, and local test command.
2. Inspect existing tokens, patterns, responsive behavior, loading/error/empty states, and data sources before changing markup.
3. Implement the smallest cohesive change. Verify keyboard navigation, accessible names, focus behavior, and reduced-motion preferences for changed interactions.
4. Run the app in a real browser or configured browser integration; inspect console/network errors and compare screenshots at target viewports.

## Verification and failure modes

A successful build does not verify rendering or interaction. Check narrow widths, long text, empty/loading/error states, keyboard access, and browser console. Avoid brittle selectors, hard-coded sleeps, and screenshots without the viewport/context recorded.
