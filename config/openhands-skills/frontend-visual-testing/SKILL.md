---
name: frontend-visual-testing
description: Use for frontend visual testing; Capture stable screenshots at target breakpoints.
---

Define viewport sizes, browser, content and expected interaction states. Capture stable screenshots after deterministic readiness, inspect layout, overflow, contrast and focus, and compare intentional changes against a known baseline. Record browser console or network errors and retain evidence when relevant.

## Workflow

1. Identify the actual application entry point, test command, browser engine, viewport, locale, color scheme, and fixture data.
2. Start the app with the documented command, wait for its ready signal, and exercise the user path through the configured browser integration. Capture console and network failures as well as a screenshot.
3. Compare the rendered state to explicit acceptance criteria at normal and narrow viewports. Check keyboard use and accessible names for changed controls.
4. Stop the app and browser cleanly; preserve screenshots and traces only when they are useful evidence.

## Verification and failure modes

A successful HTTP response does not prove correct rendering or interaction. Avoid brittle sleeps and selectors tied to incidental markup; wait on observable state and report browser setup limits.

