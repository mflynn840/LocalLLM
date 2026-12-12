---
noteId: "66a1a350f5de11f1b2f7537b22d2b452"
tags: []

---

# Unity and Unreal game development profiles

This stack provisions two separate selectable OpenHands Agent Profiles:

- **Unity-Development-Studio** keeps the existing Unity project and Unity MCP workflow, then adds the shared asset catalog, mandatory actual-pixel review, and `task_tool_set` for bounded specialist delegation.
- **Unreal-Development-Studio** targets native `.uproject` projects, C++/Blueprints, Epic's Unreal MCP when reachable, engine-native asset imports, and Automation Framework/Gauntlet checks.

The profile setup script attempts to rename the prior Unity-only **Game-Development-Studio** profile in place. If the running Agent Server version does not support profile rename, the old name remains as a Unity compatibility alias and receives the same native-only instructions. The active profile is not changed automatically. Select the engine profile when starting a conversation.

Both profiles forbid replacing game work with JavaScript, HTML, Canvas, Phaser, or a generic browser game. A Unity WebGL build is allowed only when Unity itself produces it. If the selected engine or project cannot run, the agent reports that blocker and continues with supported native project files.

## Automated design and visual loop

The `game-development-loop` skill is selected automatically for either game profile. It takes the agent through project discovery, design pillars and acceptance checks, a small playable slice, one bounded engine check, VLM inspection of real screenshot pixels, fixes, and a final evidence report. Unity MCP screenshots should return image content. Unreal uses screenshot-capable MCP tools when present or an engine-native capture path. If the selected LLM cannot inspect images, the agent should switch to an available local vision model or report visual review as blocked; text descriptions and filenames do not count as pixel review.

Both profiles expose asynchronous subagent tools in Docker mode. They direct the parent to delegate independent design, asset-license, code-review and focused test work to `gameplay-design-reviewer`, `asset-license-reviewer`, `diff-reviewer` and `test-runner`. One parent owns integration and final VLM review. Calls that mutate a single live Editor remain serialized.

## Unreal MCP connection

Epic's built-in Unreal MCP is available in Unreal Engine 5.9+ and is Experimental. The default server is `http://127.0.0.1:8000/mcp`; it has no authentication and must remain loopback-only. The stack registers an `unreal-mcp` entry but leaves it disabled by default because no Unreal Editor is installed in the current checked paths and a Docker container cannot directly access the Editor's loopback socket. Keep `OPENHANDS_UNREAL_MCP_ENABLED=false` until a trusted local relay has been configured and tested from OpenHands; set `OPENHANDS_UNREAL_MCP_URL` to the relay URL, then restart/configure the OpenHands stack. Do not bind Epic's server to `0.0.0.0` or expose it to LAN/public networks.

OpenHands MCP supports Streamable HTTP. The Unreal MCP skill requires tool-schema discovery, a read-only connection check, and serialized editor mutations. Current engine/editor availability is checked per task; adding the MCP entry does not imply a live Editor session.

## Shared asset vault and catalog

`game-assets-mcp` maintains a cross-game catalog under `GAME_ASSET_VAULT_PATH` (default `./runtime/game-development`). It contains `catalog.sqlite3`, original downloads, thumbnails and provenance. Agents see it read-only at `/game-assets`; its MCP service owns writes. The service also mounts only the configured workspace and Unity project as import destinations. `copy_asset_to_project` requires a verified native Unity or Unreal project, confines copies to `Assets/ThirdParty/` or `Content/ThirdParty/`, rejects paths outside those mounts, and writes a per-asset license notice under `ThirdPartyNotices/GameAssetVault/`.

Qdrant's `game_assets` collection stores semantic vectors made from metadata, descriptions, and VLM-generated preview captions using the configured text embedder. SQLite retains the canonical manifest and supplies lexical search if Qdrant is unavailable. The current image understanding path captions image previews with the configured local VLM and embeds those captions; it is not a native joint image/text embedding model.

Tools include Poly Haven search/inspect/download (`search_polyhaven_assets`, `inspect_polyhaven_asset`, `download_polyhaven_asset`), ambientCG search/inspect/download (`search_ambientcg_assets`, `inspect_ambientcg_asset`, `download_ambientcg_asset`), provenance-required `import_asset_from_url` and `import_local_asset`, and local `search_game_assets`, `get_game_asset`, `copy_asset_to_project`, and `game_asset_library_status`. For other providers, inspect the exact item's current license and provide its license URL, attribution and provenance before import. The generic downloader only accepts HTTPS URLs on the asset-source allowlist, limits downloads to 768 MiB by default, and safely extracts supported ZIP art/audio files only when requested. Executable and source-code files in ZIPs are rejected.

The 1.5 TB setting is a configurable storage ceiling (`GAME_ASSET_VAULT_MAX_BYTES`), not a reservation, disk allocation, or bulk-download target. Individual downloads are explicit and size-limited. To place the vault on a large disk, set `GAME_ASSET_VAULT_PATH` in `.env` to an existing writable host directory and ensure its owner/group matches `OPENHANDS_UID` / `OPENHANDS_WORKSPACE_GID`.

## Start and use

Set the vault and Unity paths in `.env` if the defaults do not match the machine. With the Strata backend, `STRATA_VISION=cpu` (the default) enables local VLM asset captions. Other local backends can be wired by setting `GAME_ASSET_VLM_URL` and `GAME_ASSET_VLM_MODEL`; the default never routes asset thumbnails through a remote model. Then start the OpenHands profile using the usual stack script. The startup sequence builds and starts `game-assets-mcp`, registers its tools and the optional Unreal MCP entry, and refreshes the selectable profiles.

Select **Unity-Development-Studio** or **Unreal-Development-Studio** from the agent-profile selector before starting a game task. For Unity, use the configured absolute `OPENHANDS_UNITY_PROJECT_PATH`. For Unreal, put the real `.uproject` under the selected `/projects` workspace or configure/mount the project there; the current host has no Unreal project or Editor, so live MCP, compile, PIE and visual runtime checks need an Unreal installation and project.

Before an agent changes a game, ask it to state the player loop, short acceptance checks, and target project. During implementation it should use the shared asset catalog and inspect actual screenshot image content after visual changes. Review the final build path, controls, engine logs, imported-asset credits, and any checks that could not run.
