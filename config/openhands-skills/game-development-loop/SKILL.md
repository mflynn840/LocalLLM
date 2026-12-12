---
name: "game-development-loop"
description: Use for designing, implementing, and reviewing real Unity or Unreal games with a playable slice, visual-language-model feedback, and focused engine checks.
---

# Game Design and Playtest Loop

Use the engine named by the selected profile. The profile is the engine boundary: the Unity profile builds a Unity project; the Unreal profile builds an Unreal project. Read the project's actual engine version and conventions before editing.

## Native game requirement

- A requested game must be implemented in the selected engine as a native project: Unity scenes, C# and project assets; or Unreal `.uproject`, `Source/`, `Content/`, Blueprints and engine assets.
- Never substitute JavaScript, HTML, Canvas, Phaser, a browser mockup, or a generic web app for the game. Do not label one of those a playable native game. If the engine, editor, project, target SDK or MCP connection is unavailable, make useful native project changes that are supported by the repository and clearly identify what cannot be run. Do not pivot to a different engine without the user's request.
- A Unity WebGL deliverable is valid only when it is built from the Unity project. Browser automation may inspect that compiled output; it does not implement or replace gameplay.

## Design and implementation loop

1. **Understand the game and project.** Read the engine version, project structure, source control status, existing instructions, target platforms, installed packages/plugins, input setup, render pipeline, build settings and the active level or scene. Preserve user changes and existing engine conventions.
2. **Write observable design intent.** State player role/fantasy, core repeated action, short core loop, goal, controls, failure/recovery, and 3–5 design pillars. Convert the request into a small vertical slice and concrete acceptance checks before adding breadth.
3. **Find reusable licensed assets.** Search the shared `game-asset-library` first and relevant open asset sources when needed. Check exact per-item license, intended use, attribution, provenance, scale, style, format, engine version and dependencies. Avoid duplicate downloads and paid assets. Keep the source catalog untouched; import/copy to engine-owned project folders and preserve provenance in project documentation.
4. **Build the native playable slice.** Implement the smallest end-to-end loop using engine-native systems and assets. Prefer small gameplay components and data-driven settings. Build or run early enough to catch engine/compiler errors before adding polish.
5. **Run one bounded gameplay check.** Use the engine's test/build/runtime tools for the acceptance checks. When direct player input is available, write a short input sequence and expected result and perform one focused play session. Record actual output, logs and blockers.
6. **Review actual pixels with a vision-language model.** Capture a real Game/PIE/build screenshot or short frame sequence after visual changes. Pass actual image content to the active image-capable model; a filename, text summary, scene graph, or prompt description is not visual evidence. If the selected model does not accept image content, use `switch_llm` to choose the configured local vision-capable model when available. If none is available, report visual review as blocked; do not fabricate observations. Compare visible pixels to the design pillars and check framing, readability, visual hierarchy, scale, contrast, clipping, material consistency, feedback, and whether the player can identify what to do. Record concrete defects with evidence. Do not claim visual approval from code inspection alone.
7. **Revise and review again.** Fix high-impact visual/playability issues, recapture, and inspect the changed pixels. Use at most four visual iterations for a bounded feature, then report any remaining defect or missing runtime access. Do not claim a loop passed unless the relevant in-engine evidence exists.
8. **Close with evidence.** Review changed files and acceptance checks. Report engine/version, playable project or build location, controls, assets and license credits, checks run, screenshot/playtest evidence, and any blocker.

## Subagents and orchestration

- Delegate independent read-only work where it helps: design critique, architecture/code review, asset provenance search, or a focused test/build check. Give each child one bounded output and pass exact paths and acceptance criteria.
- Keep one parent responsible for project integration, design intent, the final VLM pixel review, and the user-facing result. Do not let children edit overlapping files or concurrently mutate one live editor. Unreal MCP calls execute on the Editor game thread; serialize calls to a given Editor.
- Start independent children before waiting, use bounded polling, verify their evidence, and stop/poll obsolete work. Inference may serialize even when child tasks overlap.
- For multistep autonomous work, use the game profile with the checkpointed agent orchestrator. Preserve checkpoints, distinguish implementation evidence from reviewer claims, and stop when an engine/tool blocker needs user access rather than silently changing technology.
