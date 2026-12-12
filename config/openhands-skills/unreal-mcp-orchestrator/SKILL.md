---
name: "unreal-mcp-orchestrator"
description: Use when building or reviewing a native Unreal Engine project through Epic's Unreal MCP, C++, Blueprints, PIE, automation tests, and screenshots.
---

# Unreal Engine MCP Operator Guide

Use this only with the `Unreal-Development-Studio` profile. Use the project's checked-in `.uproject`, engine version, plugins, `Config/`, `Source/`, `Content/`, build scripts and target configuration. Never create a JavaScript/HTML substitute when Unreal is missing.

## Connection and safety

- Prefer Epic's Unreal MCP built into Unreal Engine 5.9+ when available. It is Experimental and its tools/data formats can change. Keep the Editor's unauthenticated server bound to loopback; do not expose it to LAN or public networks. In this stack, `unreal-mcp` stays disabled unless a trusted local bridge is configured and reachable.
- The default Epic endpoint is `http://127.0.0.1:8000/mcp`. An MCP server's presence in the tool list does not prove an Editor is connected. Call a read-only tool or inspect returned Unreal instance metadata first. If unavailable, stop retrying and proceed only with repository-supported native Unreal code/config work, reporting that Editor review is blocked.
- Discover the actual tool schemas. If Unreal has Tool Search enabled, first inspect toolsets and descriptions, then use its documented dispatcher. Never invent tool names, argument shapes, asset paths, or Blueprint pin types.
- Epic calls execute on the Editor game thread. Serialize editor mutations and keep each call bounded. Avoid concurrent MCP requests to one Editor and avoid changing Editor configuration or enabling experimental plugins without need.
- MCP can control an editor but isn't proof of a successful compile, PIE session, packaged build, test or playtest. Capture and report actual status/log output.

## Native Unreal workflow

1. Confirm the selected workspace contains a genuine `.uproject`. Read `.uproject`, engine version, target files, `Config/DefaultEngine.ini`, maps, plugins and source control status before editing.
2. Find the existing gameplay path and choose a small vertical slice. Use C++/Blueprints and native assets. Keep reflected UCLASS/USTRUCT/UENUM declarations compatible with Unreal Header Tool; keep module dependencies explicit in `*.Build.cs` and guard editor-only code.
3. Use source-controlled content under `Content/` and native code under the project's `Source/`. Avoid editing generated `Intermediate/`, `Binaries/`, DerivedDataCache or engine installation files. Do not regenerate/project-upgrade unless required and backed up.
4. Search shared assets through `game-asset-library`; import into `Content/ThirdParty/<Provider>/`, check scale/materials/collision/skeleton compatibility, and preserve per-asset license/source notices. Keep the vault source immutable.
5. Build the relevant target using the project's installed UnrealBuildTool/Editor. Use focused Unreal Automation Framework tests for logic and Gauntlet or a bounded launch for end-to-end sessions when available. Inspect the exact build/test log.
6. Capture real Editor/PIE/game frames using available Unreal MCP tools or a native engine capture path. Have the active vision-language model inspect image content against the design pillars, then fix concrete issues and capture again. If no screenshot-capable endpoint is connected, report the visual-review blocker.
7. Deliver a runnable native Unreal project or package, its map, controls, test/build evidence, asset credits, and remaining limitations.

For Epic's setup and current connection behavior, use the official [Unreal MCP documentation](https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor); do not expose its unauthenticated loopback server.
