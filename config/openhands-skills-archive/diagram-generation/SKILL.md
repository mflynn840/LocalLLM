---
noteId: be8a6f87ed3111f18cc4bf548aaf502a
tags: []
name: diagram-generation
description: Use for diagram generation; Identify entities and relationships.
---

Determine audience, system boundary and level of detail. Extract entities and relationships from source evidence, label meaningful flows and direction, and render with readable layout. Check each edge against the implementation and provide an editable source when the user needs one.

## Workflow

1. Identify the UI framework, route/component ownership, supported browsers, viewport range, accessibility requirements, and local test command.
2. Inspect existing tokens, patterns, responsive behavior, loading/error/empty states, and data sources before changing markup.
3. Implement the smallest cohesive change. Verify keyboard navigation, accessible names, focus behavior, and reduced-motion preferences for changed interactions.
4. Run the app in a real browser or configured browser integration; inspect console/network errors and compare screenshots at target viewports.

## Verification and failure modes

A successful build does not verify rendering or interaction. Check narrow widths, long text, empty/loading/error states, keyboard access, and browser console. Avoid brittle selectors, hard-coded sleeps, and screenshots without the viewport/context recorded.
