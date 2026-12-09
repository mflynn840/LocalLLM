"""Workspace-scoped Blender automation MCP for OpenHands."""

# SPDX-License-Identifier: GPL-3.0-or-later
# See THIRD_PARTY_NOTICES.md for the adapted MCP for Blender scene-summary code.

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from cad_mcp_common import WorkspaceOutput, bounded_text, workspace_output_path, workspace_path
from blender_mcp_upstream_tools import SCENE_DEFAULT_FIELDS, SCENE_FIELDS, SCENE_SUMMARY, build, format_scene_summary

try:  # OpenHands SDK currently bundles MCP v2.
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.utilities.types import Image
    from mcp_types import CallToolResult, TextContent
except ImportError:  # Keep the tool testable with the stack's pinned MCP v1.
    from mcp.server.fastmcp import FastMCP as MCPServer
    from mcp.server.fastmcp.utilities.types import Image
    from mcp.types import CallToolResult, TextContent


SERVER = MCPServer("Local Blender")
MAX_SCRIPT_BYTES = 1_000_000
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_RENDER_WIDTH = 2048
MAX_RENDER_HEIGHT = 2048
MAX_LOOK_VIEWS = 6
MAX_LOOK_TOTAL_BYTES = 32 * 1024 * 1024
ALLOWED_ENGINES = {"BLENDER_EEVEE_NEXT", "CYCLES", "BLENDER_WORKBENCH"}
LOOK_ANGLES = {
    "front": (0.0, -1.0, 0.0),
    "back": (0.0, 1.0, 0.0),
    "left": (-1.0, 0.0, 0.0),
    "right": (1.0, 0.0, 0.0),
    "top": (0.0, -0.001, 1.0),
    "three_quarter": (1.0, -1.0, 0.7),
    "front_right": (1.0, -1.0, 0.55),
    "front_left": (-1.0, -1.0, 0.55),
    "rear_right": (1.0, 1.0, 0.55),
    "rear_left": (-1.0, 1.0, 0.55),
}


def blender_executable() -> Path:
    """Find the Blender binary inside the project workspace or on PATH."""
    configured = os.environ.get("BLENDER_BIN", "").strip()
    if configured:
        candidate = Path(configured).resolve(strict=False)
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            raise ValueError("BLENDER_BIN does not point to an executable file.")
        return candidate
    workspace_candidate = workspace_path("tools/blender-4.2.5-linux-x64/blender", must_exist=True)
    if workspace_candidate.is_file() and os.access(workspace_candidate, os.X_OK):
        return workspace_candidate
    path_candidate = shutil.which("blender")
    if path_candidate:
        return Path(path_candidate)
    raise ValueError("Blender was not found. Install Blender or set BLENDER_BIN to its executable.")


def _run_blender(
    script: str, *, blend_file: str = "", timeout_seconds: int = 300,
    pass_fds: tuple[int, ...] = (),
) -> dict[str, Any]:
    if not isinstance(script, str) or not script.strip():
        raise ValueError("Blender Python script must not be empty.")
    if len(script.encode("utf-8")) > MAX_SCRIPT_BYTES:
        raise ValueError(f"Blender script exceeds the {MAX_SCRIPT_BYTES}-byte limit.")
    if not 1 <= timeout_seconds <= 7200:
        raise ValueError("timeout_seconds must be between 1 and 7200.")
    blend_path = workspace_path(blend_file, must_exist=True) if blend_file else None
    if blend_path and (not blend_path.is_file() or blend_path.suffix.lower() != ".blend"):
        raise ValueError("blend_file must be an existing .blend file in the workspace.")
    binary = blender_executable()
    workspace_root = str(workspace_path("."))
    wrapped_script = f'''import os as _openhands_os
import stat as _openhands_stat
import bpy as _openhands_bpy
_openhands_os.umask(0o002)
_openhands_before_path = _openhands_os.path.realpath(_openhands_bpy.data.filepath) if _openhands_bpy.data.filepath else ""
try:
    _openhands_before_stat = _openhands_os.stat(_openhands_before_path) if _openhands_before_path else None
except OSError:
    _openhands_before_stat = None
try:
    exec(compile({script!r}, __file__, "exec"), globals(), globals())
except BaseException:
    import traceback as _openhands_traceback
    print("__OPENHANDS_BLENDER_SCRIPT_ERROR__")
    _openhands_traceback.print_exc()
finally:
    try:
        _openhands_saved = _openhands_os.path.realpath(_openhands_bpy.data.filepath) if _openhands_bpy.data.filepath else ""
        _openhands_root = _openhands_os.path.realpath({workspace_root!r})
        if (_openhands_saved and
                _openhands_os.path.commonpath((_openhands_root, _openhands_saved)) == _openhands_root and
                _openhands_os.path.isfile(_openhands_saved)):
            _openhands_stat_after = _openhands_os.stat(_openhands_saved)
            _openhands_changed = _openhands_saved != _openhands_before_path or _openhands_before_stat is None or (
                _openhands_stat_after.st_mtime_ns != _openhands_before_stat.st_mtime_ns or
                _openhands_stat_after.st_size != _openhands_before_stat.st_size
            )
            if _openhands_changed:
                _openhands_root_gid = _openhands_os.stat(_openhands_root).st_gid
                if _openhands_stat_after.st_uid == _openhands_os.getuid():
                    if _openhands_stat_after.st_gid != _openhands_root_gid:
                        _openhands_os.chown(_openhands_saved, -1, _openhands_root_gid)
                    _openhands_mode = _openhands_stat.S_IMODE(_openhands_os.stat(_openhands_saved).st_mode)
                    _openhands_os.chmod(_openhands_saved, _openhands_mode | _openhands_stat.S_IRGRP | _openhands_stat.S_IWGRP)
                elif _openhands_stat_after.st_gid != _openhands_root_gid or not (
                        _openhands_stat.S_IMODE(_openhands_stat_after.st_mode) & _openhands_stat.S_IWGRP):
                    print("__OPENHANDS_PERMISSION_WARNING__ saved Blender file is not writable through the workspace group: " + _openhands_saved)
    except (OSError, ValueError) as _openhands_permission_error:
        print("__OPENHANDS_PERMISSION_WARNING__ " + str(_openhands_permission_error))
'''
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".py", delete=False) as source:
        source.write(wrapped_script)
        script_path = Path(source.name)
    command = [str(binary), "--background"]
    if blend_path:
        command.append(str(blend_path))
    else:
        command.append("--factory-startup")
    command.extend(["--python", str(script_path)])
    try:
        process = subprocess.Popen(
            command,
            cwd=str(workspace_path(".")),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
            pass_fds=pass_fds,
            env={**os.environ, "BLENDER_USER_CONFIG": "/tmp/openhands-blender-config",
                 "BLENDER_USER_SCRIPTS": "/tmp/openhands-blender-scripts"},
        )
        try:
            output, _ = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            output, _ = process.communicate()
            return {"exit_code": 124, "timed_out": True, "output": bounded_text(output)}
        script_failed = "__OPENHANDS_BLENDER_SCRIPT_ERROR__" in output
        exit_code = 1 if script_failed and process.returncode == 0 else process.returncode
        return {"exit_code": exit_code, "timed_out": False, "output": bounded_text(output)}
    finally:
        script_path.unlink(missing_ok=True)


def _json_payload(output: str, marker: str) -> dict[str, Any] | list[Any]:
    for line in reversed(output.splitlines()):
        marker_index = line.find(marker)
        if marker_index >= 0:
            try:
                result = json.loads(line[marker_index + len(marker):].strip())
            except json.JSONDecodeError as exc:
                raise RuntimeError("Blender returned malformed inspection data.") from exc
            if isinstance(result, (dict, list)):
                return result
    tail = output[-8000:].strip()
    detail = f" Blender output:\n{tail}" if tail else " Blender returned no stdout."
    raise RuntimeError("Blender did not return the requested inspection data." + detail)


@SERVER.tool()
def blender_info() -> str:
    """Report Blender version, render engines, Python version, and registered 3MF/mesh import-export operators."""
    script = r'''import bpy, json, sys
operators = []
for group_name in dir(bpy.ops):
    if group_name.startswith("_"):
        continue
    try:
        group = getattr(bpy.ops, group_name)
        for name in dir(group):
            if "3mf" in name.lower() or (group_name in {"wm", "export_scene", "import_scene"}
                                          and name in {"obj_export", "obj_import", "stl_export", "stl_import",
                                                       "ply_export", "ply_import", "fbx", "gltf"}):
                operators.append(group_name + "." + name)
    except Exception:
        pass
print("__OPENHANDS_BLENDER_JSON__" + json.dumps({
    "version": bpy.app.version_string,
    "version_tuple": list(bpy.app.version),
    "python": sys.version.split()[0],
    "render_engines": sorted(getattr(item, "identifier", str(item)) for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items),
    "mesh_io_operators": sorted(operators),
    "background": bpy.app.background,
}, sort_keys=True))'''
    result = _run_blender(script, timeout_seconds=60)
    if result["exit_code"] != 0:
        raise RuntimeError(f"Blender information check failed:\n{result['output'][-6000:]}")
    return json.dumps(_json_payload(result["output"], "__OPENHANDS_BLENDER_JSON__"), indent=2)


@SERVER.tool()
def inspect_blend(path: str, include_materials: bool = True) -> str:
    """Inspect a workspace .blend: objects, dimensions, materials, modifiers, camera, and mesh manifold counts."""
    blend = workspace_path(path, must_exist=True)
    if not blend.is_file() or blend.suffix.lower() != ".blend":
        raise ValueError("path must be an existing .blend file in the workspace.")
    include = "True" if include_materials else "False"
    script = f'''import bpy, json, math
include_materials = {include}
objects = []
for obj in bpy.data.objects:
    row = {{"name": obj.name, "type": obj.type,
           "location": [round(float(x), 6) for x in obj.location],
           "dimensions": [round(float(x), 6) for x in obj.dimensions],
           "modifiers": [m.name + ":" + m.type for m in obj.modifiers]}}
    if obj.type == "MESH":
        import bmesh
        mesh = obj.data
        bm = bmesh.new()
        bm.from_mesh(mesh)
        row["vertices"] = len(mesh.vertices)
        row["edges"] = len(mesh.edges)
        row["faces"] = len(mesh.polygons)
        row["boundary_edges"] = sum(1 for edge in bm.edges if edge.is_boundary)
        row["non_manifold_edges"] = sum(1 for edge in bm.edges if not edge.is_manifold)
        bm.free()
    if include_materials:
        row["materials"] = [m.name if m else None for m in obj.data.materials] if hasattr(obj.data, "materials") else []
    objects.append(row)
scene = bpy.context.scene
print("__OPENHANDS_BLEND_JSON__" + json.dumps({{
    "file": bpy.data.filepath,
    "blender_version": bpy.app.version_string,
    "scene": scene.name,
    "camera": scene.camera.name if scene.camera else None,
    "render_engine": scene.render.engine,
    "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
    "collections": [c.name for c in bpy.data.collections],
    "object_count": len(objects),
    "objects": objects,
}}, ensure_ascii=False))'''
    result = _run_blender(script, blend_file=str(blend), timeout_seconds=180)
    if result["exit_code"] != 0:
        raise RuntimeError(f"Could not inspect .blend file:\n{result['output'][-8000:]}")
    return json.dumps(_json_payload(result["output"], "__OPENHANDS_BLEND_JSON__"), ensure_ascii=False, indent=2)


@SERVER.tool()
def get_scene_info(
    path: str,
    query: str = "",
    root: str = "",
    fields: list[str] | None = None,
    limit: int = 20,
) -> str:
    """Summarize a workspace .blend scene as concise text. Filter by object name with query, inspect a hierarchy with root, and select fields such as size, topology, materials, modifiers, and settings."""
    blend = workspace_path(path, must_exist=True)
    if not blend.is_file() or blend.suffix.lower() != ".blend":
        raise ValueError("path must be an existing .blend file in the workspace.")
    if len(query) > 256 or len(root) > 256:
        raise ValueError("query and root must be 256 characters or fewer.")
    if query and root:
        raise ValueError("Use query or root, not both.")
    if not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500.")
    selected_fields = list(SCENE_DEFAULT_FIELDS if fields is None else dict.fromkeys(fields))
    if not all(isinstance(field, str) for field in selected_fields):
        raise ValueError("fields must be an array of known field names.")
    unknown = [field for field in selected_fields if field not in SCENE_FIELDS]
    if unknown:
        raise ValueError(f"Unknown scene fields: {', '.join(unknown)}. Choose from: {', '.join(SCENE_FIELDS)}")
    script = build(SCENE_SUMMARY, {
        "query": query,
        "root": root,
        "limit": limit,
        "fields": selected_fields,
    })
    result = _run_blender(script, blend_file=str(blend), timeout_seconds=180)
    if result["exit_code"] != 0:
        raise RuntimeError(f"Could not summarize Blender scene:\n{result['output'][-8000:]}")
    summary = _json_payload(result["output"], "__MCP_RESULT__")
    if summary.get("error"):
        return f"Error: {summary['error']}"
    return format_scene_summary(summary, selected_fields)


@SERVER.tool()
def run_blender_script(
    script: str,
    blend_file: str = "",
    timeout_seconds: int = 600,
    path: str = "",
) -> str:
    """Run inline Blender Python in a fresh process; set blend_file after the first saved scene."""
    if not isinstance(script, str) or not script.strip():
        raise ValueError("The required script argument must contain Blender Python code.")
    try:
        compile(script, "<run_blender_script>", "exec")
    except SyntaxError as exc:
        return json.dumps({
            "exit_code": 2,
            "timed_out": False,
            "output": f"Blender Python syntax error at line {exc.lineno}: {exc.msg}\n{exc.text or ''}",
        }, ensure_ascii=False)
    if path and blend_file:
        raise ValueError("Use path or blend_file, not both.")
    blend_file = path or blend_file
    try:
        result = _run_blender(script, blend_file=blend_file, timeout_seconds=timeout_seconds)
    except (OSError, ValueError) as exc:
        result = {"exit_code": 2, "timed_out": False,
                  "output": f"Blender tool input error: {exc}"}
    return json.dumps(result, ensure_ascii=False, indent=2)


@SERVER.tool()
def render_blend(
    path: str,
    output_path: str = "",
    width: int = 1280,
    height: int = 960,
    frame: int = 1,
    engine: str = "BLENDER_EEVEE_NEXT",
    samples: int = 32,
    auto_camera: bool = True,
    timeout_seconds: int = 1800,
) -> Any:
    """Render a workspace .blend to PNG and return the actual image content to vision for iterative review."""
    blend = workspace_path(path, must_exist=True)
    if not blend.is_file() or blend.suffix.lower() != ".blend":
        raise ValueError("path must be an existing .blend file in the workspace.")
    output = workspace_output_path(output_path or str(blend.with_name(f"{blend.stem}_preview.png")), suffix=".png")
    if not 64 <= width <= MAX_RENDER_WIDTH or not 64 <= height <= MAX_RENDER_HEIGHT:
        raise ValueError(f"width and height must be between 64 and {MAX_RENDER_WIDTH} pixels.")
    if not 1 <= frame <= 100_000:
        raise ValueError("frame must be between 1 and 100000.")
    if engine not in ALLOWED_ENGINES:
        raise ValueError(f"engine must be one of {sorted(ALLOWED_ENGINES)}.")
    if not 1 <= samples <= 4096:
        raise ValueError("samples must be between 1 and 4096.")
    if not 1 <= timeout_seconds <= 7200:
        raise ValueError("timeout_seconds must be between 1 and 7200.")
    available_engines = json.loads(blender_info()).get("render_engines", [])
    if engine not in available_engines:
        raise ValueError(f"Render engine {engine} is unavailable in this Blender build; available engines: {available_engines}.")
    camera_enabled = "True" if auto_camera else "False"
    script = f'''import bpy, json, math
from mathutils import Vector
scene = bpy.context.scene
scene.frame_set({frame})
scene.render.engine = {engine!r}
scene.render.resolution_x = {width}
scene.render.resolution_y = {height}
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
if scene.render.engine == "CYCLES":
    scene.cycles.samples = {samples}
elif hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
    scene.eevee.taa_render_samples = {samples}
if scene.camera is None and {camera_enabled}:
    points = [obj.matrix_world @ Vector(corner) for obj in scene.objects if obj.type == "MESH" for corner in obj.bound_box]
    if not points:
        raise RuntimeError("Scene has no camera and no mesh objects to frame.")
    minimum = Vector((min(p[i] for p in points) for i in range(3)))
    maximum = Vector((max(p[i] for p in points) for i in range(3)))
    center = (minimum + maximum) * 0.5
    radius = max((maximum - minimum).length * 0.5, 0.1)
    camera_data = bpy.data.cameras.new("_openhands_preview_camera")
    camera = bpy.data.objects.new("_openhands_preview_camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = center + Vector((2.3, -3.2, 2.0)) * radius
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 50
    scene.camera = camera
    if not any(obj.type == "LIGHT" for obj in scene.objects):
        light_data = bpy.data.lights.new("_openhands_preview_area", "AREA")
        light_data.energy = max(900.0 * radius, 1000.0)
        light_data.shape = "DISK"
        light_data.size = radius * 2.5
        light = bpy.data.objects.new("_openhands_preview_area", light_data)
        scene.collection.objects.link(light)
        light.location = center + Vector((-2.0, -2.0, 3.0)) * radius
        light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
scene.render.filepath = __OPENHANDS_OUTPUT_PATH__
bpy.ops.render.render(write_still=True)
print("__OPENHANDS_RENDER_JSON__" + json.dumps({{"output": scene.render.filepath, "engine": scene.render.engine, "frame": scene.frame_current}}))'''
    staged = WorkspaceOutput(output, suffix=".png")
    try:
        script = script.replace("__OPENHANDS_OUTPUT_PATH__", repr(str(staged.path)))
        result = _run_blender(
            script, blend_file=str(blend), timeout_seconds=timeout_seconds,
            pass_fds=staged.pass_fds,
        )
        if result["exit_code"] != 0:
            raise RuntimeError(f"Blender render failed:\n{result['output'][-10000:]}")
        details = _json_payload(result["output"], "__OPENHANDS_RENDER_JSON__")
        image_data = staged.read_bytes()
        if len(image_data) <= 8 or len(image_data) > MAX_IMAGE_BYTES:
            raise RuntimeError(f"Rendered PNG is missing or exceeds the {MAX_IMAGE_BYTES}-byte image delivery limit.")
        if not image_data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("Blender did not create a valid PNG image.")
        staged.commit()
        summary = {"bytes": len(image_data), **details, "output": str(output)}
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(summary, ensure_ascii=False)),
                                       Image(data=image_data, format="png").to_image_content()])
    finally:
        staged.close()


def _look_impl(
    path: str = "",
    mode: str = "angles",
    image_path: str = "",
    views: list[str] | None = None,
    target: list[str] | None = None,
    output_prefix: str = "",
    max_size: int = 768,
    engine: str = "BLENDER_EEVEE_NEXT",
    samples: int = 16,
    timeout_seconds: int = 1800,
    overwrite: bool = True,
) -> Any:
    """Return actual pixels; angle views include front-right, front-left, rear-right, rear-left, and three-quarter."""
    if mode == "image":
        relative_image = image_path
        if relative_image and path and not Path(relative_image).is_absolute():
            base = workspace_path(path, must_exist=True)
            joined = base / relative_image if base.is_dir() else None
            if joined is not None and joined.is_file():
                relative_image = str(joined)
        source = workspace_path(relative_image or path, must_exist=True)
        if not source.is_file() or source.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            raise ValueError("image mode needs a workspace PNG or JPEG file.")
        if source.stat().st_size <= 8 or source.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError(f"Image must be between 9 bytes and {MAX_IMAGE_BYTES} bytes.")
        image_data = source.read_bytes()
        if source.suffix.lower() == ".png":
            if not image_data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("The selected file does not contain a PNG image.")
            image = Image(data=image_data, format="png").to_image_content()
        else:
            if not image_data.startswith(b"\xff\xd8\xff"):
                raise ValueError("The selected file does not contain a JPEG image.")
            image = Image(data=image_data, format="jpeg").to_image_content()
        return CallToolResult(content=[
            TextContent(type="text", text=f"Image for visual review: {source} ({len(image_data)} bytes)."),
            image,
        ])

    if mode not in {"angles", "camera"}:
        raise ValueError("mode must be angles, camera, or image.")
    blend = workspace_path(path, must_exist=True)
    if not blend.is_file() or blend.suffix.lower() != ".blend":
        raise ValueError("path must be an existing .blend file in the workspace.")
    if not 64 <= max_size <= 1024:
        raise ValueError("max_size must be between 64 and 1024 pixels.")
    if engine not in ALLOWED_ENGINES:
        raise ValueError(f"engine must be one of {sorted(ALLOWED_ENGINES)}.")
    if not 1 <= samples <= 4096:
        raise ValueError("samples must be between 1 and 4096.")
    if not 1 <= timeout_seconds <= 7200:
        raise ValueError("timeout_seconds must be between 1 and 7200.")
    requested_views = list(views or ["front", "right", "top", "three_quarter"])
    if any(not isinstance(name, str) or not name.strip() for name in requested_views):
        raise ValueError("views must contain non-empty view names.")
    selected_views = list(dict.fromkeys(
        name.strip().lower().replace("-", "_").replace(" ", "_")
        for name in requested_views
    ))
    if mode == "camera":
        selected_views = ["camera"]
    if not 1 <= len(selected_views) <= MAX_LOOK_VIEWS:
        raise ValueError(f"views must contain 1-{MAX_LOOK_VIEWS} unique view names.")
    unknown = [name for name in selected_views if name != "camera" and name not in LOOK_ANGLES]
    if unknown:
        raise ValueError(f"Unknown view names: {', '.join(unknown)}. Choose from: {', '.join(LOOK_ANGLES)}")
    target_names = list(dict.fromkeys(target or []))
    if any(not isinstance(name, str) or not name.strip() or len(name) > 256 for name in target_names):
        raise ValueError("target must contain non-empty object names no longer than 256 characters.")
    output_stem = output_prefix.strip() or f"{blend.stem}_look"
    if len(output_stem) > 128 or Path(output_stem).name != output_stem or output_stem in {".", ".."}:
        raise ValueError("output_prefix must be a simple filename prefix (no directory path).")
    output_paths = {
        name: workspace_output_path(str(blend.parent / f"{output_stem}_{name}.png"), suffix=".png")
        for name in selected_views
    }
    staged_outputs: dict[str, WorkspaceOutput] = {}
    try:
        for name, output in output_paths.items():
            staged_outputs[name] = WorkspaceOutput(output, suffix=".png", overwrite=overwrite)
    except Exception:
        for staged in staged_outputs.values():
            staged.close()
        raise

    args_json = json.dumps({
        "views": selected_views,
        "target": target_names,
        "outputs": {name: str(staged.path) for name, staged in staged_outputs.items()},
        "max_size": max_size,
        "engine": engine,
        "samples": samples,
    })
    body = r'''import bpy, json, math
from mathutils import Vector
ARGS = json.loads(__ARGS__)
scene = bpy.context.scene
depsgraph = bpy.context.evaluated_depsgraph_get()
views = ARGS["views"]
target_names = ARGS["target"]
if target_names:
    missing = [name for name in target_names if name not in bpy.data.objects]
    if missing:
        raise RuntimeError("No object named " + ", ".join(repr(name) for name in missing))
    targets = []
    def add_tree(obj):
        if obj not in targets:
            targets.append(obj)
            for child in obj.children:
                add_tree(child)
    for name in target_names:
        add_tree(bpy.data.objects[name])
else:
    targets = [obj for obj in scene.objects if obj.type == "MESH" and obj.visible_get()]
points = []
for obj in targets:
    try:
        evaluated = obj.evaluated_get(depsgraph)
        points.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    except Exception:
        points.append(obj.matrix_world.translation.copy())
if not points:
    raise RuntimeError("The scene has no visible mesh objects to frame; specify target for non-mesh objects.")
minimum = Vector((min(point[i] for point in points) for i in range(3)))
maximum = Vector((max(point[i] for point in points) for i in range(3)))
center = (minimum + maximum) * 0.5
radius = max((maximum - minimum).length * 0.5, 0.05)
scene.render.engine = ARGS["engine"]
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.resolution_percentage = 100
original_width, original_height = scene.render.resolution_x, scene.render.resolution_y
scene.render.resolution_x = ARGS["max_size"]
scene.render.resolution_y = ARGS["max_size"]
if scene.render.engine == "CYCLES":
    scene.cycles.samples = ARGS["samples"]
elif hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
    scene.eevee.taa_render_samples = ARGS["samples"]
original_camera = scene.camera
created = []
if not any(obj.type == "LIGHT" for obj in scene.objects):
    light_data = bpy.data.lights.new("_openhands_look_area", "AREA")
    light_data.energy = max(900.0 * radius, 1000.0)
    light_data.shape = "DISK"
    light_data.size = radius * 2.5
    light = bpy.data.objects.new("_openhands_look_area", light_data)
    scene.collection.objects.link(light)
    light.location = center + Vector((-2.0, -2.0, 3.0)) * radius
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
    created.append(light)
results = []
for name in views:
    if name == "camera":
        if original_camera is None:
            raise RuntimeError("The scene has no camera. Use mode=angles or set a scene camera.")
        camera = original_camera
        scene.render.resolution_x = ARGS["max_size"]
        aspect = original_width / max(1, original_height)
        scene.render.resolution_y = max(64, min(ARGS["max_size"], round(ARGS["max_size"] / aspect)))
    else:
        camera_data = bpy.data.cameras.new("_openhands_look_" + name)
        camera = bpy.data.objects.new("_openhands_look_" + name, camera_data)
        scene.collection.objects.link(camera)
        created.append(camera)
        directions = __DIRECTIONS__
        direction = Vector(directions[name]).normalized()
        camera.location = center + direction * (radius / math.sin(math.radians(22.0)) * 1.15)
        camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.lens = 50
        camera.data.clip_start = max(0.001, radius * 0.001)
        camera.data.clip_end = max(1000.0, radius * 10.0)
        scene.camera = camera
    output = ARGS["outputs"][name]
    scene.render.filepath = output
    bpy.ops.render.render(write_still=True)
    results.append({"view": name, "output": output, "width": scene.render.resolution_x,
                    "height": scene.render.resolution_y, "frame": scene.frame_current,
                    "engine": scene.render.engine})
for obj in created:
    data = obj.data
    object_type = obj.type
    bpy.data.objects.remove(obj, do_unlink=True)
    if object_type == "CAMERA":
        bpy.data.cameras.remove(data)
    elif object_type == "LIGHT":
        bpy.data.lights.remove(data)
scene.camera = original_camera
print("__OPENHANDS_LOOK_JSON__" + json.dumps(results))'''
    script = body.replace("__ARGS__", repr(args_json)).replace("__DIRECTIONS__", repr(LOOK_ANGLES))
    try:
        result = _run_blender(
            script, blend_file=str(blend), timeout_seconds=timeout_seconds,
            pass_fds=tuple(fd for staged in staged_outputs.values() for fd in staged.pass_fds),
        )
        if result["exit_code"] != 0:
            raise RuntimeError(f"Blender multi-view render failed:\n{result['output'][-10000:]}")
        details = _json_payload(result["output"], "__OPENHANDS_LOOK_JSON__")
        lines = [
            "Multi-view Blender preview. Review these actual renders and revise the model if needed.",
            *(f"{item['view']}: {item['width']}x{item['height']} ({output_paths[item['view']]})" for item in details),
        ]
        content: list[Any] = [TextContent(type="text", text="\n".join(lines))]
        total_bytes = 0
        rendered = []
        for item in details:
            staged = staged_outputs[item["view"]]
            image_data = staged.read_bytes()
            if len(image_data) <= 8:
                raise RuntimeError(f"Blender did not create the requested {item['view']} preview.")
            total_bytes += len(image_data)
            if total_bytes > MAX_LOOK_TOTAL_BYTES:
                raise RuntimeError(f"Multi-view images exceed the {MAX_LOOK_TOTAL_BYTES}-byte tool response limit.")
            if not image_data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError(f"Blender returned an invalid {item['view']} PNG.")
            rendered.append((item, staged, image_data))
        for _item, staged, _image_data in rendered:
            staged.commit()
        for item, _staged, image_data in rendered:
            content.append(TextContent(type="text", text=f"View: {item['view']}"))
            content.append(Image(data=image_data, format="png").to_image_content())
        return CallToolResult(content=content)
    finally:
        for staged in staged_outputs.values():
            staged.close()


@SERVER.tool()
def look(
    path: str = "",
    mode: str = "angles",
    image_path: str = "",
    views: list[str] | None = None,
    target: list[str] | None = None,
    output_prefix: str = "",
    max_size: int = 768,
    engine: str = "BLENDER_EEVEE_NEXT",
    samples: int = 16,
    timeout_seconds: int = 1800,
    overwrite: bool = True,
) -> Any:
    """Return real image pixels and readable validation/render errors for Blender previews."""
    try:
        return _look_impl(
            path=path, mode=mode, image_path=image_path, views=views, target=target,
            output_prefix=output_prefix, max_size=max_size, engine=engine,
            samples=samples, timeout_seconds=timeout_seconds, overwrite=overwrite,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Blender look error: {exc}")],
            isError=True,
        )

if __name__ == "__main__":
    SERVER.run(transport="stdio")
