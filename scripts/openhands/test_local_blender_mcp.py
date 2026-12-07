"""Protocol-level smoke test for OpenHands' single local Blender MCP."""

from __future__ import annotations

import asyncio
import base64
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ImageContent


WORKSPACE = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
SERVER = Path("/opt/agent-canvas/blender_mcp.py")
BLENDER = os.environ.get("BLENDER_BIN", "/projects/tools/blender-4.2.5-linux-x64/blender")


def result_text(result) -> str:
    return "\n".join(item.text for item in result.content if hasattr(item, "text"))


def is_error(result) -> bool:
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


def mime_type(image) -> str:
    return str(getattr(image, "mime_type", getattr(image, "mimeType", "")))


async def smoke() -> None:
    if not SERVER.is_file():
        raise FileNotFoundError(f"local Blender MCP is missing from the image: {SERVER}")
    if not Path(BLENDER).is_file():
        raise FileNotFoundError(f"pinned Blender binary is missing: {BLENDER}")

    with tempfile.TemporaryDirectory(prefix="openhands-local-blender-", dir=WORKSPACE) as temp:
        blend_path = Path(temp) / "local-smoke.blend"
        rel_blend = blend_path.relative_to(WORKSPACE).as_posix()
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env={
                **os.environ,
                "BLENDER_BIN": BLENDER,
                "OPENHANDS_WORKSPACE_PATH": str(WORKSPACE),
            },
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                listed = await session.list_tools()
                tools = {tool.name: tool for tool in listed.tools}
                required = {"run_blender_script", "inspect_blend", "look"}
                if missing := sorted(required - tools.keys()):
                    raise AssertionError(f"Missing local Blender MCP tools: {missing}")

                schema = getattr(tools["run_blender_script"], "input_schema", None)
                if schema is None:
                    schema = tools["run_blender_script"].inputSchema
                if "script" not in schema.get("required", []):
                    raise AssertionError(
                        "run_blender_script must require its inline script argument; schema="
                        + repr(schema)
                    )
                if "script_path" in schema.get("properties", {}):
                    raise AssertionError("run_blender_script must not expose a script_path fallback")

                code = f'''import bpy
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1)
body = bpy.context.object
body.name = "OpenHandsLocalBlenderSmoke"
body.scale = (1.7, 0.8, 0.6)
bpy.ops.object.shade_smooth()
mat = bpy.data.materials.new("Signal Red")
mat.diffuse_color = (0.8, 0.015, 0.01, 1.0)
body.data.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath={str(blend_path)!r})
print("SMOKE_SCENE_SAVED=" + bpy.data.filepath)'''
                executed = await session.call_tool(
                    "run_blender_script", {"script": code, "timeout_seconds": 120}
                )
                if is_error(executed) or not blend_path.is_file():
                    raise RuntimeError("inline Blender edit/save failed: " + result_text(executed))

                inspected = await session.call_tool("inspect_blend", {"path": rel_blend})
                if is_error(inspected) or "OpenHandsLocalBlenderSmoke" not in result_text(inspected):
                    raise RuntimeError("scene inspection failed: " + result_text(inspected))

                preview = await session.call_tool(
                    "look",
                    {
                        "path": rel_blend,
                        "mode": "angles",
                        "views": ["three_quarter"],
                        "max_size": 256,
                        "output_prefix": "smoke_preview",
                    },
                )
                if is_error(preview):
                    raise RuntimeError("local Blender look failed: " + result_text(preview))
                images = [item for item in preview.content if isinstance(item, ImageContent)]
                if len(images) != 1 or mime_type(images[0]) != "image/png":
                    raise AssertionError(f"look returned {len(images)} PNG image contents; expected one")
                if not base64.b64decode(images[0].data).startswith(b"\x89PNG\r\n\x1a\n"):
                    raise AssertionError("look returned invalid PNG image bytes")

                image_name = "smoke_preview_three_quarter.png"
                reference = await session.call_tool(
                    "look",
                    {"path": temp, "mode": "image", "image_path": image_name},
                )
                if is_error(reference):
                    raise RuntimeError("relative reference image lookup failed: " + result_text(reference))
                reference_images = [item for item in reference.content if isinstance(item, ImageContent)]
                if len(reference_images) != 1 or mime_type(reference_images[0]) != "image/png":
                    raise AssertionError("relative reference image lookup did not return a PNG")

                print("LOCAL_BLENDER_MCP=PASS")
                print("TOOL_COUNT=" + str(len(tools)))
                print("INLINE_SCRIPT_SCHEMA=PASS")
                print("SCENE_SAVE_AND_INSPECT=PASS")
                print("PNG_PIXEL_DELIVERY=PASS")


if __name__ == "__main__":
    asyncio.run(smoke())
