---
name: "unity-mcp-orchestrator"
description: Use when operating Unity through MCP; guides scene edits, scripts, tests, editor state, and screenshots.
---

# Unity-MCP Operator Guide

This skill helps you effectively use the Unity Editor with MCP tools and resources.

## OpenHands adapter note

OpenHands exposes Unity MCP resources through `list_unity_resources` and
`read_unity_resource(uri="mcpforunity://editor/state")`. Use these tools for the resource-first
workflow below. Do not pass resource URIs to `find_in_file` or `batch_execute`; those tools do not
read MCP resources.

The OpenHands agent server runs in a container, but new conversations default to **My PC (WSL)**:
the terminal bridge runs commands as the WSL user against the host's files. Docker execution is
opt-in. A terminal reset must preserve the selected mode and working directory; if a reset appears
to move into the container, do not continue or edit files there. Reconfirm `pwd` and the requested
project path, then report the mode mismatch. A healthy Unity MCP proxy can still have no connected
Editor. Read `mcpforunity://editor/state` once. If it reports `no_unity_session`, stop retrying MCP
calls and use the host Unity CLI. If the state reports only `stale_status`, make one safe read-only
MCP call such as `manage_scene(action="get_active")`: proceed with MCP only if that call succeeds;
otherwise use the CLI. Do not repeatedly refresh or poll the stale resource. When the host terminal
bridge is available, pass `--project-path` on each Unity CLI command.

The MCPForUnity package skips its HTTP auto-start handler in batch mode unless the Unity Editor
process inherited `UNITY_MCP_ALLOW_BATCH=1`. Its `MCPForUnity.AutoStartOnLoad` preference must
also be enabled. The environment variable cannot be added to an already-running Editor. If a
batch-mode Editor has no Unity MCP session, check its process environment and the auto-start
preference once; do not treat `/health` on the proxy as proof of Editor connectivity. If the
project is saved and restarting is appropriate, close it with the guarded CLI command and reopen
with the environment flag:

```bash
unity projects close --if-saved --timeout 60 "$OPENHANDS_UNITY_PROJECT_PATH"
UNITY_MCP_ALLOW_BATCH=1 unity projects open "$OPENHANDS_UNITY_PROJECT_PATH" \
  --batchmode --until-ready --timeout 300 --args='-nographics'
```

If `--if-saved` refuses to close the Editor, preserve it and use the host Unity CLI. After a
successful launch, confirm the process inherited the flag and make one safe read-only MCP call
before relying on scene or script tools.

The dealership project is mounted into both services at the exact path configured by
`OPENHANDS_UNITY_PROJECT_PATH` (currently `/home/michael/Code/Dealership-simulator`). Use that
absolute root for Unity project reads and file edits. The `local-file-edit` MCP is configured to
allow this extra root; use its file tools with absolute paths under the project. Its
`create_file` tool requires both `path` and `content`. The built-in OpenHands `file_editor` has a
separate workspace root at `/projects`; do not assume it can see the Unity mount. Use the host
terminal bridge for Unity CLI commands and as a filesystem fallback only when the mounted
`local-file-edit` MCP is unavailable. When `mcpforunity://editor/state` is fresh and reports a
ready Editor (or the safe read-only MCP check above succeeds when the resource alone is stale),
use Unity MCP tools such as `create_script` and `script_apply_edits` for C# scripts and Editor
actions. Do not author C# source with shell `printf` or `echo`. After file edits, read the saved
file back. An `ENOENT` on a hidden sibling temporary file (for example
`.Name.cs.<random>.tmp`) means the editing process cannot see that path; check its mount and
allowed-root configuration before treating it as a missing host file.
For MCP write validation or JSON errors, inspect the exact error and tool schema; a rejected call
did not write a file and cannot establish a sync failure. Claim write corruption only after a
successful call followed by a mismatched readback. Do not switch to base64 as a default workaround.
Verify the target contents after a host-side write. If a terminal command times out, send
Ctrl+C once, inspect the exact result, and reset the terminal only if the shell remains
unresponsive. Do not repeat a long write based on the model's guess that the command was
garbled; compare the action arguments and saved-file readback first.

For log reads, filter the known headless Unity warning `deleting an allocation that is older
than its permitted lifetime of 4 frames`; it is benign allocator spam and can hide useful
lines in a short tail. Prefer a timestamp or cursor since the last check, or read a larger
window and filter it, rather than repeatedly polling `--tail 3`.

## Template Notice

Examples in `references/workflows.md` and `references/tools-reference.md` are reusable templates. They may be inaccurate across Unity versions, package setups (UGUI/TMP/Input System), and project-specific conventions. Please check console, compilation errors, or use screenshot after implementation.

Before applying a template:
- Validate targets/components first via resources and `find_gameobjects`.
- Treat names, enum values, and property payloads as placeholders to adapt.

## Quick Start: Resource-First Workflow

**Always read relevant resources before using tools.** This prevents errors and provides the necessary context.

```
1. Check editor state     → mcpforunity://editor/state
2. Understand the scene   → mcpforunity://scene/gameobject-api
3. Find what you need     → find_gameobjects or resources
4. Take action            → tools (manage_gameobject, create_script, script_apply_edits, apply_text_edits, validate_script, delete_script, get_sha, etc.)
5. Verify results         → read_console, manage_camera(action="screenshot"), resources
```

**If a tool you need is not in your tool list, it is not necessarily missing.** Check these before troubleshooting the connection:

- **Project custom tools** (C# `[McpForUnityTool]`): with project-scoped tools enabled on the server, they are *not* callable by name. List them via `mcpforunity://custom-tools` and run them with `execute_custom_tool(tool_name="...", parameters={...})`. With it disabled, they are registered as ordinary tools and appear in your list.
- **Disabled tool groups**: over HTTP, a session starts with only the `core` group enabled. Over stdio, all groups start enabled and are then synced to the tool toggles in the Unity editor, so a tool can still be hidden. `manage_tools(action="list_groups")` shows the groups, `manage_tools(action="activate", group="...")` enables one.

## Critical Best Practices

### 1. After Writing/Editing Scripts: Wait for Compilation and Check Console

```python
# After create_script or script_apply_edits:
# Both tools already trigger AssetDatabase.ImportAsset + RequestScriptCompilation automatically.
# No need to call refresh_unity — just wait for compilation to finish, then check console.

# 1. Poll editor state until compilation completes
# Read mcpforunity://editor/state → wait until is_compiling == false

# 2. Check for compilation errors
read_console(types=["error"], count=10, include_stacktrace=True)
```

**Why:** Unity must compile scripts before they're usable. `create_script` and `script_apply_edits` already trigger import and compilation automatically — calling `refresh_unity` afterward is redundant.

### 2. Use `batch_execute` for Multiple Operations

```python
# 10-100x faster than sequential calls
batch_execute(
    commands=[
        {"tool": "manage_gameobject", "params": {"action": "create", "name": "Cube1", "primitive_type": "Cube"}},
        {"tool": "manage_gameobject", "params": {"action": "create", "name": "Cube2", "primitive_type": "Cube"}},
        {"tool": "manage_gameobject", "params": {"action": "create", "name": "Cube3", "primitive_type": "Cube"}}
    ],
    parallel=True  # Hint only: Unity may still execute sequentially
)
```

**Max 25 commands per batch by default (configurable in Unity MCP Tools window, max 100).** Use `fail_fast=True` for dependent operations.

**Tip:** Also use `batch_execute` for discovery — batch multiple `find_gameobjects` calls instead of calling them one at a time:
```python
batch_execute(commands=[
    {"tool": "find_gameobjects", "params": {"search_term": "Camera", "search_method": "by_component"}},
    {"tool": "find_gameobjects", "params": {"search_term": "Player", "search_method": "by_tag"}},
    {"tool": "find_gameobjects", "params": {"search_term": "GameManager", "search_method": "by_name"}}
])
```

### 3. Use Screenshots to Verify Visual Results

```python
# Basic screenshot (saves to Assets/, returns file path only)
manage_camera(action="screenshot")

# Inline screenshot (returns base64 PNG directly to the AI)
manage_camera(action="screenshot", include_image=True)

# Use a specific camera and cap resolution for smaller payloads
manage_camera(action="screenshot", camera="MainCamera", include_image=True, max_resolution=512)

# Batch surround: captures front/back/left/right/top/bird_eye around the scene
manage_camera(action="screenshot", batch="surround", max_resolution=256)

# Batch surround centered on a specific object
manage_camera(action="screenshot", batch="surround", view_target="Player", max_resolution=256)

# Positioned screenshot: place a temp camera and capture in one call
manage_camera(action="screenshot", view_target="Player", view_position=[0, 10, -10], max_resolution=512)

# Scene View screenshot: capture what the developer sees in the editor
manage_camera(action="screenshot", capture_source="scene_view", include_image=True)

# Scene View framed on a specific object
manage_camera(action="screenshot", capture_source="scene_view", view_target="Canvas", include_image=True)
```

**Best practices for AI scene understanding:**
- Use `include_image=True` when you need to *see* the scene, not just save a file.
- Use `batch="surround"` for a comprehensive overview (6 angles, one command).
- Use `view_target`/`view_position` to capture from a specific viewpoint without needing a scene camera.
- Use `capture_source="scene_view"` to see the editor viewport (gizmos, wireframes, grid).
- Keep `max_resolution` at 256–512 to balance quality vs. token cost.

```python
# Agentic camera loop: point, shoot, analyze
manage_gameobject(action="look_at", target="MainCamera", look_at_target="Player")
manage_camera(action="screenshot", camera="MainCamera", include_image=True, max_resolution=512)
# → Analyze image, decide next action

# Multi-view screenshot (6-angle contact sheet)
manage_camera(action="screenshot_multiview", max_resolution=480)

# Scene View for editor-level inspection (shows gizmos, debug overlays, etc.)
manage_camera(action="screenshot", capture_source="scene_view", view_target="Player", include_image=True)
```

### 4. Check Console After Major Changes

```python
read_console(
    action="get",
    types=["error", "warning"],  # Focus on problems
    count=10,
    format="detailed"
)
```

### 5. Always Check `mcpforunity://editor/state` Before Complex Operations

```python
# Read mcpforunity://editor/state to check:
# - is_compiling: Wait if true
# - is_domain_reload_pending: Wait if true  
# - ready_for_tools: Only proceed if true
# - blocking_reasons: Why tools might fail
```

## Parameter Type Conventions

These are common patterns, not strict guarantees. `manage_components.set_property` payload shapes can vary by component/property; if a template fails, inspect the component resource payload and adjust.

### Vectors (position, rotation, scale, color)
```python
# Both forms accepted:
position=[1.0, 2.0, 3.0]        # List
position="[1.0, 2.0, 3.0]"     # JSON string
```

### Booleans
```python
# Both forms accepted:
include_inactive=True           # Boolean
include_inactive="true"         # String
```

### Colors
```python
# Auto-detected format:
color=[255, 0, 0, 255]         # 0-255 range
color=[1.0, 0.0, 0.0, 1.0]    # 0.0-1.0 normalized (auto-converted)
```

### Paths
```python
# Assets-relative (default):
path="Assets/Scripts/MyScript.cs"

# URI forms:
uri="mcpforunity://path/Assets/Scripts/MyScript.cs"
uri="file:///full/path/to/file.cs"
```

## Core Tool Categories

| Category | Key Tools | Use For |
|----------|-----------|---------|
| **Scene** | `manage_scene`, `find_gameobjects` | Scene operations, finding objects |
| **Objects** | `manage_gameobject`, `manage_components` | Creating/modifying GameObjects |
| **Scripts** | `create_script`, `script_apply_edits`, `validate_script` | C# code management (auto-refreshes on create/edit) |
| **Assets** | `manage_asset`, `manage_prefabs` | Asset operations. **Prefab instantiation** is done via `manage_gameobject(action="create", prefab_path="...")`, not `manage_prefabs`. |
| **Editor** | `manage_editor`, `execute_menu_item`, `read_console` | Editor control, package deployment (`deploy_package`/`restore_package` actions) |
| **Testing** | `inspect_unity_test_capabilities`, `run_unity_tests`, `run_tests`, `get_test_job` | Unity Test Framework; the adapter runner starts one bounded job and returns a compact result |
| **Batch** | `batch_execute` | Parallel/bulk operations |
| **Camera** | `manage_camera` | Camera management (Unity Camera + Cinemachine). **Tier 1** (always available): create, target, lens, priority, list, screenshot. **Tier 2** (requires `com.unity.cinemachine`): brain, body/aim/noise pipeline, extensions, blending, force/release. 7 presets: follow, third_person, freelook, dolly, static, top_down, side_scroller. Resource: `mcpforunity://scene/cameras`. Use `ping` to check Cinemachine availability. See [tools-reference.md](references/tools-reference.md#camera-tools). |
| **Graphics** | `manage_graphics` | Rendering and post-processing management. 33 actions across 5 groups: **Volume** (create/configure volumes and effects, URP/HDRP), **Bake** (lightmaps, light probes, reflection probes, Edit mode only), **Stats** (draw calls, batches, memory), **Pipeline** (quality levels, pipeline settings), **Features** (URP renderer features: add, remove, toggle, reorder). Resources: `mcpforunity://scene/volumes`, `mcpforunity://rendering/stats`, `mcpforunity://pipeline/renderer-features`. Use `ping` to check pipeline status. See [tools-reference.md](references/tools-reference.md#graphics-tools). |
| **Packages** | `manage_packages` | Install, remove, search, and manage Unity packages and scoped registries. Query actions: list installed, search registry, get info, ping, poll status. Mutating actions: add/remove packages, embed for editing, add/remove scoped registries, force resolve. Validates identifiers, warns on git URLs, checks dependents before removal (`force=true` to override). See [tools-reference.md](references/tools-reference.md#package-tools). |
| **Physics** | `manage_physics` | Manage 3D and 2D physics (21 actions). Settings, collision matrix, materials, joints (14 types). Queries: `raycast`, `raycast_all`, `linecast`, `shapecast` (sphere/box/capsule sweep), `overlap`. Forces: `apply_force` (AddForce/AddTorque/AddExplosionForce with ForceMode). Rigidbody: `get_rigidbody`, `configure_rigidbody` (mass, drag, gravity, constraints, collision detection). Validation: scene-wide checks. Simulation: `simulate_step` in edit mode. See [tools-reference.md](references/tools-reference.md#physics-tools). |
| **ProBuilder** | `manage_probuilder` | 3D modeling, mesh editing, complex geometry. **When `com.unity.probuilder` is installed, prefer ProBuilder shapes over primitive GameObjects** for editable geometry, multi-material faces, or complex shapes. Supports 12 shape types, face/edge/vertex editing, smoothing, and per-face materials. See [ProBuilder Guide](references/probuilder-guide.md). |
| **UI** | `manage_ui`, `batch_execute` with `manage_gameobject` + `manage_components` | **UI Toolkit**: Use `manage_ui` to create UXML/USS files, attach UIDocument, inspect visual trees. **uGUI (Canvas)**: Use `batch_execute` for Canvas, Panel, Button, Text, Slider, Toggle, Input Field. **Read `mcpforunity://project/info` first** to detect uGUI/TMP/Input System/UI Toolkit availability. (see [UI workflows](references/workflows.md#ui-creation-workflows)) |
| **Docs** | `unity_reflect`, `unity_docs` | API verification and documentation lookup. **`unity_reflect`** inspects live C# APIs via reflection (requires Unity connection): `search` types across assemblies, `get_type` for member summary, `get_member` for full signatures. **`unity_docs`** fetches official docs from docs.unity3d.com (no Unity connection needed): `get_doc` (ScriptReference), `get_manual` (Manual pages), `get_package_doc` (package docs), `lookup` (parallel search all sources + project assets). **Trust hierarchy: reflection > project assets > docs.** Workflow: `unity_reflect` search -> get_type -> get_member -> `unity_docs` lookup. See [tools-reference.md](references/tools-reference.md#docs-tools). |

## Common Workflows

### Creating a New Script and Using It

```python
# 1. Create the script (automatically triggers import + compilation)
create_script(
    path="Assets/Scripts/PlayerController.cs",
    contents="using UnityEngine;\n\npublic class PlayerController : MonoBehaviour\n{\n    void Update() { }\n}"
)

# 2. Wait for compilation to finish
# Read mcpforunity://editor/state → wait until is_compiling == false

# 3. Check for compilation errors
read_console(types=["error"], count=10)

# 4. Only then attach to GameObject
manage_gameobject(action="modify", target="Player", components_to_add=["PlayerController"])
```

### Finding and Modifying GameObjects

```python
# 1. Find by name/tag/component (returns IDs only)
result = find_gameobjects(search_term="Enemy", search_method="by_tag", page_size=50)

# 2. Get full data via resource
# mcpforunity://scene/gameobject/{instance_id}

# 3. Modify using the ID
manage_gameobject(action="modify", target=instance_id, position=[10, 0, 0])
```

### Bounded Game Test Workflow

Use the Unity Test Framework for Unity gameplay checks. Do not default to Playwright for a native Unity game. Use Playwright only for a browser/WebGL build.

1. Map the requested change to at most three observable acceptance checks. Prefer focused EditMode tests for pure rules and PlayMode tests for scene, physics, input, UI, and player interactions.
2. Call `inspect_unity_test_capabilities` once when the available test or runtime tools are unclear. Read `mcpforunity://editor/state` once before Editor actions.
3. Run one scoped test with `run_unity_tests(mode="PlayMode", test_names=["GameplayTests.PlayerCanInteract"], wait_timeout_seconds=30)`. A test name, group, category, or assembly filter is required; set `run_all=true` only for an explicitly requested full suite. This tool starts one job and waits once for at most 60 seconds.
4. If the result is still running, do not start another run. Use `get_test_job` once with the returned `job_id`, or report the job ID and progress. If a test fails, inspect its failure and make a concrete fix before one retry.
5. If an acceptance check needs a manual smoke test that automated tests cannot cover, write the exact input and expected result first. Use one targeted host command lookup, such as `unity command --project-path "<project>" --query input --limit 10 --format json`; do not dump the full command catalog or search variants repeatedly. Run one short scenario, inspect the console or one Game View screenshot, and stop Play Mode.
6. When the Editor MCP is unavailable, use the host CLI with an explicit project and timeout: `unity test "<project>" --mode PlayMode --filter "GameplayTests.PlayerCanInteract" --timeout 120`. Do not repeat a timed-out test without diagnosing the cause.

If the scene has missing scripts or startup errors, investigate those before gameplay testing. Stop after one failed test and one evidence-based retry. Do not keep toggling Play Mode or probing commands to find a successful test. State which checks completed and which remain blocked.

## Pagination Pattern

Large queries return paginated results. Always follow `next_cursor`:

```python
cursor = 0
all_items = []
while True:
    result = manage_scene(action="get_hierarchy", page_size=50, cursor=cursor)
    all_items.extend(result["data"]["items"])
    if not result["data"].get("next_cursor"):
        break
    cursor = result["data"]["next_cursor"]
```

## Multi-Instance Workflow

When multiple Unity Editors are running:

```python
# 1. List instances via resource: mcpforunity://instances
# 2. Set active instance
set_active_instance(instance="MyProject@abc123")
# 3. All subsequent calls route to that instance
```

## Error Recovery

| Symptom | Cause | Solution |
|---------|-------|----------|
| Tools return "busy" | Compilation in progress | Wait, check `mcpforunity://editor/state` |
| "stale_file" error | File changed since SHA | Re-fetch SHA with `get_sha`, retry |
| Connection lost | Domain reload | Wait ~5s, reconnect |
| Commands fail silently | Wrong instance | Check `set_active_instance` |

## Reference Files

For detailed schemas and examples:

- **[tools-reference.md](references/tools-reference.md)**: Complete tool documentation with all parameters
- **[resources-reference.md](references/resources-reference.md)**: All available resources and their data
- **[workflows.md](references/workflows.md)**: Extended workflow examples and patterns
