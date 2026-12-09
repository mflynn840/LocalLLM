from __future__ import annotations

import base64
import json
import os
import stat
from pathlib import Path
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

    def test_blender_python_syntax_errors_are_reported_before_launch(self):
        with patch.object(blender_mcp, "blender_executable") as executable:
            result = json.loads(blender_mcp.run_blender_script(script="value = 08"))
        executable.assert_not_called()
        self.assertEqual(result["exit_code"], 2)
        self.assertIn("syntax error", result["output"])

    def test_blender_workspace_path_errors_are_returned_to_the_agent(self):
        outside = Path(tempfile.gettempdir()) / "outside-cad-scene.blend"
        outside.touch()
        try:
            with patch.object(blender_mcp, "blender_executable") as executable:
                result = json.loads(blender_mcp.run_blender_script(
                    script="import bpy", blend_file=str(outside),
                ))
            executable.assert_not_called()
            self.assertEqual(result["exit_code"], 2)
            self.assertIn("inside the configured project workspace", result["output"])
        finally:
            outside.unlink(missing_ok=True)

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
            failed_script = json.loads(blender_mcp.run_blender_script(
                script="import bpy\nraise RuntimeError('expected smoke failure')",
                blend_file=str(blend),
            ))
            scene = json.loads(blender_mcp.inspect_blend(str(blend)))
            render = blender_mcp.render_blend(
                str(blend), str(png), width=128, height=128, timeout_seconds=180,
            )
            image_review = blender_mcp.look(
                path=str(self.root), mode="image", image_path=png.name,
            )
            angle_review = blender_mcp.look(
                path=str(blend), views=["front-right", "rear-left"],
                output_prefix="automotive_review", max_size=128, samples=1,
                timeout_seconds=180,
            )
            invalid_angle_review = blender_mcp.look(path=str(blend), views=["front-rightish"])
        images = [item for item in render.content if isinstance(item, ImageContent)]
        viewed = [item for item in image_review.content if isinstance(item, ImageContent)]
        angled = [item for item in angle_review.content if isinstance(item, ImageContent)]
        invalid_angle_text = " ".join(
            item.text for item in invalid_angle_review.content if hasattr(item, "text")
        )

        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(blend.stat().st_mode & stat.S_IWGRP, "Blender-saved files must be writable by the shared workspace group")
        self.assertEqual(path_result["exit_code"], 0)
        self.assertEqual(failed_script["exit_code"], 1)
        self.assertIn("expected smoke failure", failed_script["output"])
        self.assertEqual(scene["objects"][0]["name"], "SmokeCube")
        self.assertEqual(scene["objects"][0]["faces"], 6)
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].mimeType, "image/png")
        self.assertTrue(base64.b64decode(images[0].data).startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(len(viewed), 1)
        self.assertEqual(viewed[0].mimeType, "image/png")
        self.assertEqual(len(angled), 2)
        self.assertTrue(all(item.mimeType == "image/png" for item in angled))
        self.assertIn("Unknown view names: front_rightish", invalid_angle_text)

    def test_workspace_paths_reject_files_outside_the_project(self):
        outside = Path(tempfile.gettempdir()) / "outside-cad-file.stl"
        outside.touch()
        try:
            with self.assertRaisesRegex(ValueError, "inside the configured project workspace"):
                common.workspace_path(str(outside), must_exist=True)
        finally:
            outside.unlink(missing_ok=True)

    def test_workspace_output_creates_missing_parents_without_following_symlinks(self):
        output = common.workspace_output_path("generated/previews/scene.png", suffix=".png")
        self.assertEqual(output, self.root / "generated" / "previews" / "scene.png")
        self.assertTrue(output.parent.is_dir())

        with tempfile.TemporaryDirectory() as outside_dir:
            outside = Path(outside_dir)
            link = self.root / "linked"
            link.symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink|unsafe"):
                common.workspace_output_path(str(link / "escaped.png"), suffix=".png")
            self.assertFalse((outside / "escaped.png").exists())

    def test_workspace_output_rejects_parent_swapped_to_symlink_during_creation(self):
        original_parent = self.root / "parent"
        original_parent.mkdir()
        saved_parent = self.root / "saved-parent"
        with tempfile.TemporaryDirectory() as outside_dir:
            outside = Path(outside_dir)
            real_mkdir = common.os.mkdir
            swapped = False

            def swap_then_mkdir(name, mode=0o777, *, dir_fd=None):
                nonlocal swapped
                if name == "nested" and not swapped:
                    os.rename(original_parent, saved_parent)
                    original_parent.symlink_to(outside, target_is_directory=True)
                    swapped = True
                return real_mkdir(name, mode, dir_fd=dir_fd)

            with patch.object(common.os, "mkdir", side_effect=swap_then_mkdir):
                with self.assertRaisesRegex(ValueError, "symlink|unsafe"):
                    common.workspace_output_path(
                        str(original_parent / "nested" / "escaped.png"), suffix=".png"
                    )

            self.assertTrue(swapped)
            self.assertTrue((saved_parent / "nested").is_dir())
            self.assertFalse((outside / "nested").exists())

    def test_secure_workspace_output_commits_through_pinned_parent_after_path_swap(self):
        parent = self.root / "pinned"
        parent.mkdir()
        saved_parent = self.root / "saved-pinned"
        with tempfile.TemporaryDirectory() as outside_dir:
            outside = Path(outside_dir)
            staged = common.WorkspaceOutput(parent / "render.png", suffix=".png")
            try:
                parent.rename(saved_parent)
                parent.symlink_to(outside, target_is_directory=True)
                staged.path.write_bytes(b"safe staged image")
                staged.commit()
            finally:
                staged.close()

            self.assertEqual((saved_parent / "render.png").read_bytes(), b"safe staged image")
            self.assertFalse((outside / "render.png").exists())

    def test_secure_workspace_output_no_overwrite_is_atomic(self):
        output = self.root / "existing.3mf"
        with common.WorkspaceOutput(output, suffix=".3mf", overwrite=False) as staged:
            staged.path.write_bytes(b"replacement")
            output.write_bytes(b"keep this file")
            with self.assertRaises(FileExistsError):
                staged.commit()
        self.assertEqual(output.read_bytes(), b"keep this file")

if __name__ == "__main__":
    unittest.main()
