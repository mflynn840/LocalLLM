"""Tests for workspace image delivery through the file-edit MCP service."""

from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support import REPO_ROOT, load_repo_module


server = load_repo_module("file_edit_mcp_image_tests", "services", "file-edit-mcp", "server.py")

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "l9sAAAAASUVORK5CYII="
)


class FileEditMcpImageTests(unittest.TestCase):
    def test_view_image_returns_mcp_image_content_for_workspace_png(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image_path = root / "preview.png"
            image_path.write_bytes(PNG_1X1)
            with patch.object(server, "WORKSPACE_ROOT", root), patch.object(
                server, "ALLOWED_ROOTS", (root,)
            ):
                image = server.view_image("preview.png")

        content = image.to_image_content()
        self.assertEqual(content.mimeType, "image/png")
        self.assertEqual(base64.b64decode(content.data), PNG_1X1)

    def test_view_image_rejects_non_images_and_paths_outside_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir, tempfile.TemporaryDirectory() as outside:
            root = Path(temp_dir)
            text_file = root / "notes.txt"
            text_file.write_text("not an image")
            outside_image = Path(outside) / "preview.png"
            outside_image.write_bytes(PNG_1X1)
            with patch.object(server, "WORKSPACE_ROOT", root), patch.object(
                server, "ALLOWED_ROOTS", (root,)
            ):
                with self.assertRaisesRegex(ValueError, "Only PNG and JPEG"):
                    server.view_image(str(text_file))
                with self.assertRaisesRegex(ValueError, "configured project workspace"):
                    server.view_image(str(outside_image))


if __name__ == "__main__":
    unittest.main()
