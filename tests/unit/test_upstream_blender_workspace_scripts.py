from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.support import load_repo_module


workspace_scripts = load_repo_module(
    "upstream_blender_workspace_scripts",
    "services", "openhands", "third_party", "mcp-for-blender", "upstream",
    "src", "blender_mcp", "workspace_scripts.py",
)


class WorkspaceScriptReaderTests(unittest.TestCase):
    def test_reads_workspace_relative_and_absolute_python_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script = root / "cad" / "build.py"
            script.parent.mkdir()
            script.write_text("import bpy\nprint('ready')\n", encoding="utf-8")

            relative_path, relative_source = workspace_scripts.read_workspace_script(
                "cad/build.py", workspace_root=root
            )
            absolute_path, absolute_source = workspace_scripts.read_workspace_script(
                str(script), workspace_root=root
            )

            self.assertEqual(relative_path, script.resolve())
            self.assertEqual(absolute_path, script.resolve())
            self.assertEqual(relative_source, "import bpy\nprint('ready')\n")
            self.assertEqual(absolute_source, relative_source)

    def test_rejects_paths_outside_the_project_including_symlink_escape(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "project"
            root.mkdir()
            outside = base / "outside.py"
            outside.write_text("print('outside')\n", encoding="utf-8")
            link = root / "escape.py"
            link.symlink_to(outside)

            with self.assertRaisesRegex(ValueError, "inside the OpenHands project workspace"):
                workspace_scripts.read_workspace_script(str(outside), workspace_root=root)
            with self.assertRaisesRegex(ValueError, "inside the OpenHands project workspace"):
                workspace_scripts.read_workspace_script("escape.py", workspace_root=root)

    def test_rejects_non_python_and_over_limit_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            text_file = root / "script.txt"
            text_file.write_text("print('no')", encoding="utf-8")
            large_file = root / "large.py"
            large_file.write_bytes(b"x" * (workspace_scripts.MAX_WORKSPACE_SCRIPT_BYTES + 1))

            with self.assertRaisesRegex(ValueError, "existing .py file"):
                workspace_scripts.read_workspace_script("script.txt", workspace_root=root)
            with self.assertRaisesRegex(ValueError, "script exceeds"):
                workspace_scripts.read_workspace_script("large.py", workspace_root=root)

    def test_requires_a_path(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "script_path must name"):
                workspace_scripts.read_workspace_script("", workspace_root=temp)


if __name__ == "__main__":
    unittest.main()
