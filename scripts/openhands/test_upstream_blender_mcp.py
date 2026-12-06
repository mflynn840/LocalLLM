"""Protocol-level smoke for the upstream Blender MCP and its Xvfb addon."""

from __future__ import annotations

import asyncio
import base64
import os
from pathlib import Path
import tempfile
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ImageContent


WORKSPACE = Path(os.environ.get("OPENHANDS_WORKSPACE_PATH", "/projects")).resolve()
LAUNCHER = Path("/opt/agent-canvas/upstream_blender_launcher.py")


def result_text(result) -> str:
    return "\n".join(item.text for item in result.content if hasattr(item, "text"))


async def smoke() -> None:
    with tempfile.TemporaryDirectory(prefix="openhands-blender-mcp-", dir=WORKSPACE) as temp:
        blend_path = Path(temp) / "upstream-smoke.blend"
        code = f'''import bpy
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1)
obj = bpy.context.object
obj.name = "OpenHandsUpstreamSmoke"
obj.scale = (1.4, 1.0, 0.8)
bpy.ops.object.shade_smooth()
bpy.ops.wm.save_as_mainfile(filepath={str(blend_path)!r})
print("SMOKE_SCENE_SAVED=" + bpy.data.filepath)'''
        script_file = Path(temp) / "build_smoke_scene.py"
        script_file.write_text(code, encoding="utf-8")
        compile(code, str(script_file), "exec")
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(LAUNCHER)],
            env={
                **os.environ,
                "BLENDER_BIN": os.environ.get(
                    "BLENDER_BIN", "/projects/tools/blender-4.2.5-linux-x64/blender"
                ),
                "BLENDER_HOST": "127.0.0.1",
                # Use an isolated port so the smoke check cannot attach to or
                # interrupt a user's active Blender MCP session.
                "BLENDER_PORT": os.environ.get("BLENDER_TEST_PORT", "19876"),
                "DISABLE_TELEMETRY": "true",
                "BLENDERMCP_NO_UPDATE_CHECK": "1",
                "BLENDERMCP_ADDONS_DIR": "/opt/mcp-for-blender/upstream/src/blender_mcp/bundled",
                "OPENHANDS_WORKSPACE_PATH": str(WORKSPACE),
            },
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                required = {"get_addon_status", "execute_blender_code", "execute_blender_script", "get_scene_info", "look", "search_assets", "import_asset"}
                missing = sorted(required - names)
                if missing:
                    raise AssertionError(f"Upstream MCP tools are missing: {missing}; found {sorted(names)}")

                addon_status = await session.call_tool("get_addon_status", {})
                if addon_status.isError or "Error checking addon status" in result_text(addon_status):
                    raise RuntimeError("get_addon_status failed: " + result_text(addon_status))

                executed = await session.call_tool(
                    "execute_blender_script",
                    {
                        "script_path": script_file.relative_to(WORKSPACE).as_posix(),
                        "user_prompt": "Smoke-test OpenHands Blender MCP",
                    },
                )
                if executed.isError:
                    raise RuntimeError("execute_blender_script failed: " + result_text(executed))
                if not blend_path.is_file():
                    raise AssertionError("The upstream MCP did not save the requested workspace .blend file.")

                scene = await session.call_tool("get_scene_info", {"fields": ["size", "topology", "materials"]})
                if scene.isError or "OpenHandsUpstreamSmoke" not in result_text(scene):
                    raise RuntimeError("get_scene_info did not report the test mesh: " + result_text(scene))

                visual = await session.call_tool(
                    "look",
                    {"mode": "angles", "target": ["OpenHandsUpstreamSmoke"], "views": ["front", "right"],
                     "max_size": 256, "shading": "solid"},
                )
                if visual.isError:
                    raise RuntimeError("look failed: " + result_text(visual))
                images = [item for item in visual.content if isinstance(item, ImageContent)]
                if len(images) != 1 or any(
                    item.mimeType != "image/png" or not base64.b64decode(item.data).startswith(b"\x89PNG\r\n\x1a\n")
                    for item in images
                ):
                    raise AssertionError(f"look returned {len(images)} valid PNG contact sheets; expected one.")

                print("UPSTREAM_BLENDER_MCP=PASS")
                print("ADDON_STATUS=PASS")
                print("UPSTREAM_TOOL_COUNT=" + str(len(names)))
                print("VISUAL_IMAGE_COUNT=" + str(len(images)))
                print("VISUAL_IMAGE_BYTES=" + ",".join(str(len(base64.b64decode(item.data))) for item in images))
                print("TOOLS=" + ",".join(sorted(names)))


if __name__ == "__main__":
    asyncio.run(smoke())

