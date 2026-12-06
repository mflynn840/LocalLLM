from __future__ import annotations

import base64
import json
import os
import stat
from pathlib import Path
import hashlib
import inspect
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from tests.support import REPO_ROOT


SERVICE_DIR = REPO_ROOT / "services" / "openhands"
sys.path.insert(0, str(SERVICE_DIR))
sys.path.insert(0, str(REPO_ROOT / "engineering-agent-bench" / "src"))

import cad_mcp_common as common
import blender_mcp
import three_mf_mcp
from mcp.types import ImageContent
from engineering_bench.task_evaluators.cad import _inspect_3mf


CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def write_tetra_stl(path: Path) -> None:
    points = [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    with path.open("w", encoding="ascii") as stream:
        stream.write("solid tetra\n")
        for face in faces:
            stream.write(" facet normal 0 0 1\n  outer loop\n")
            for index in face:
                stream.write("   vertex %s %s %s\n" % points[index])
            stream.write("  endloop\n endfacet\n")
        stream.write("endsolid tetra\n")


class CadMcpToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=REPO_ROOT)
        self.root = Path(self.temp.name).resolve()
        self.roots_patch = patch.multiple(common, WORKSPACE_ROOT=self.root, ALLOWED_ROOTS=(self.root,))
        self.roots_patch.start()

    def tearDown(self):
        self.roots_patch.stop()
        self.temp.cleanup()

    def test_blender_edit_tool_requires_inline_code_and_has_no_script_file_route(self):
        parameters = inspect.signature(blender_mcp.run_blender_script).parameters
        self.assertIs(parameters["script"].default, inspect.Parameter.empty)
        self.assertNotIn("script_path", parameters)

    def test_3mf_maker_creates_multi_part_mm_package_for_independent_evaluator(self):
        stl = self.root / "body.stl"
        obj = self.root / "wheel.obj"
        output = self.root / "assembly.3mf"
        write_tetra_stl(stl)
        obj.write_text(
            "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
            "f 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n",
            encoding="utf-8",
        )
        manifest = [
            {"path": str(stl), "name": "Body", "material": "Red PLA", "color": "#CC2211"},
            {"path": str(obj), "name": "Wheel", "material": "Black PLA", "color": "#101010FF",
             "scale_to_mm": 10, "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 20, 0, 0]},
        ]

        result = json.loads(three_mf_mcp.create_3mf_from_meshes(
            manifest, str(output), title="Unit test assembly", description="two colored parts"))
        independent = _inspect_3mf(output)
        self.assertTrue(result["valid"])
        self.assertEqual(result["geometry_objects"], 2)
        self.assertEqual(result["materials"], 2)
        self.assertEqual(result["unit"], "millimeter")
        self.assertEqual(independent["built_triangles"], 8)
        self.assertEqual(output.stat().st_mode & 0o777, 0o664)

    def test_3mf_resource_collision_repair_preserves_original_and_color(self):
        source_stl = self.root / "part.stl"
        source = self.root / "broken.3mf"
        repaired = self.root / "repaired.3mf"
        write_tetra_stl(source_stl)
        three_mf_mcp.create_3mf_from_meshes(
            [{"path": str(source_stl), "name": "Part", "color": "#3377AA"}],
            str(self.root / "valid.3mf"),
        )
        valid = self.root / "valid.3mf"
        with ZipFile(valid) as original:
            model = ET.fromstring(original.read("3D/3dmodel.model"))
            material = model.find(f"{{{CORE}}}resources/{{{CORE}}}basematerials")
            material.set("id", "2")  # Deliberately collide with the first object ID.
            for element in model.iter():
                if element.get("pid") == "1":
                    element.set("pid", "2")
            with ZipFile(source, "w", compression=ZIP_DEFLATED) as broken:
                for name in original.namelist():
                    data = ET.tostring(model, encoding="utf-8", xml_declaration=True) if name == "3D/3dmodel.model" else original.read(name)
                    broken.writestr(name, data)
        original_bytes = source.read_bytes()
        with self.assertRaisesRegex(ValueError, "resource IDs"):
            three_mf_mcp._parse_3mf(source)

        repaired_result = three_mf_mcp._repair_resource_id_collisions(source, repaired, overwrite=False)

        self.assertTrue(repaired_result["repaired"])
        self.assertEqual(repaired_result["resource_id_map"], {"2": 3})
        self.assertTrue(repaired_result["summary"]["valid"])
        self.assertEqual(repaired_result["summary"]["materials"], 1)
        self.assertEqual(source.read_bytes(), original_bytes)

    def test_blender_bpy_inspection_and_render_return_real_png_content(self):
        binary = REPO_ROOT / "tools" / "blender-4.2.5-linux-x64" / "blender"
        if not binary.is_file() or not os.access(binary, os.X_OK):
            self.skipTest("Workspace Blender binary is unavailable.")
        blend = self.root / "smoke.blend"
        png = self.root / "smoke.png"
        script = f'''import bpy
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add(size=2)
bpy.context.object.name = "SmokeCube"
bpy.ops.wm.save_as_mainfile(filepath={str(blend)!r})'''

        with patch.object(blender_mcp, "blender_executable", return_value=binary):
            result = json.loads(blender_mcp.run_blender_script(script=script))
            path_result = json.loads(blender_mcp.run_blender_script(
                script="import bpy\nassert bpy.data.filepath.endswith('smoke.blend')",
                path=str(blend),
            ))
            scene = json.loads(blender_mcp.inspect_blend(str(blend)))
            render = blender_mcp.render_blend(str(blend), str(png), width=128, height=128)
        images = [item for item in render.content if isinstance(item, ImageContent)]

        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(blend.stat().st_mode & stat.S_IWGRP, "Blender-saved files must be writable by the shared workspace group")
        self.assertEqual(path_result["exit_code"], 0)
        self.assertEqual(scene["objects"][0]["name"], "SmokeCube")
        self.assertEqual(scene["objects"][0]["faces"], 6)
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].mimeType, "image/png")
        self.assertTrue(base64.b64decode(images[0].data).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_workspace_paths_reject_files_outside_the_project(self):
        outside = Path(tempfile.gettempdir()) / "outside-cad-file.stl"
        outside.touch()
        try:
            with self.assertRaisesRegex(ValueError, "inside the configured project workspace"):
                common.workspace_path(str(outside), must_exist=True)
        finally:
            outside.unlink(missing_ok=True)

    def test_complete_pinned_upstream_blender_source_is_vendored_intact(self):
        vendor_root = SERVICE_DIR / "third_party" / "mcp-for-blender"
        manifest = vendor_root / "VENDOR_MANIFEST.sha256"
        entries = manifest.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(entries), 98)
        for entry in entries:
            expected, relative_path = entry.split("  ", 1)
            path = vendor_root / relative_path
            self.assertTrue(path.is_file(), relative_path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected, relative_path)
        self.assertTrue((vendor_root / "upstream" / "src/blender_mcp/server.py").is_file())
        self.assertTrue((vendor_root / "upstream" / "src/blender_mcp/bundled/addon.py").is_file())
        self.assertTrue((vendor_root / "upstream" / "LICENSE").is_file())


if __name__ == "__main__":
    unittest.main()
