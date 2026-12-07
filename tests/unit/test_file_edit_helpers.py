import hashlib
import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.support import load_repo_module


editor = load_repo_module("file_edit_helpers", "services", "file-edit-mcp", "server.py")


class FileEditHelperTests(unittest.TestCase):
    def test_find_text_spans_exact_and_whitespace_tolerant_modes(self):
        self.assertEqual(editor.find_text_spans("one one", "one", False), [(0, 3), (4, 7)])
        self.assertEqual(editor.find_text_spans("a  b\r\n  c\r\n", "a b\n c\n", True), [(0, 11)])
        self.assertEqual(editor.find_text_spans("present\n", "missing\n", True), [])
        self.assertEqual(editor.find_text_spans("old", "missing", False), [])
        self.assertEqual(editor.find_text_spans("old", "old", True), [(0, 3)])
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            editor.find_text_spans("text", "", False)

    def test_nearest_lines_returns_ranked_context_and_handles_no_match(self):
        found = editor.nearest_lines("alpha\nnear target\ntarget nearby\nomega", "target nearby")
        self.assertTrue(found)
        self.assertEqual(found[0]["start_line"], 3)
        self.assertEqual(editor.nearest_lines("alpha", "zzzzzz"), [])

    def test_replace_spans_preserves_original_line_ending_when_requested(self):
        self.assertEqual(editor.replace_spans("old\r\n", [(0, 5)], "new", True), "new\r\n")
        self.assertEqual(editor.replace_spans("old", [(0, 3)], "new", True), "new")
        self.assertEqual(editor.replace_spans("a b a b", [(0, 3), (4, 7)], "x"), "x x")

    def test_owner_and_atomic_write_preserve_mode_and_remove_failed_staging_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "data.txt"
            target.write_text("old")
            target.chmod(0o640)
            owner = target.stat()
            with patch.object(editor, "ALLOWED_ROOTS", (Path(tmp),)):
                editor.write_atomic(target, b"new", owner, expected_sha256=hashlib.sha256(b"old").hexdigest())
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual(target.stat().st_mode & 0o777, 0o640)
            owner = target.stat()
            with patch.object(editor.os, "fstat", return_value=SimpleNamespace(st_uid=1, st_gid=2)), \
                 patch.object(editor.os, "geteuid", return_value=0), \
                 patch.object(editor.os, "fchown") as fchown:
                editor.preserve_owner(9, owner)
            fchown.assert_called_once_with(9, owner.st_uid, owner.st_gid)
            with patch.object(editor, "ALLOWED_ROOTS", (Path(tmp),)), \
                 patch.object(editor.os, "replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    editor.write_atomic(target, b"failed", owner, expected_sha256=hashlib.sha256(b"new").hexdigest())
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual([path.name for path in Path(tmp).iterdir()], ["data.txt"])

            def missing_staged_file(_source, _destination, **_kwargs):
                raise OSError("replace failed")

            with patch.object(editor, "ALLOWED_ROOTS", (Path(tmp),)), \
                 patch.object(editor.os, "replace", side_effect=missing_staged_file), \
                 patch.object(editor.os, "unlink", side_effect=FileNotFoundError):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    editor.write_atomic(target, b"failed", owner)

    def test_atomic_write_stays_inside_pinned_directory_after_symlink_swap(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            parent = root / "nested"
            parent.mkdir()
            target = parent / "file.txt"
            target.write_text("inside")
            outside_root = Path(outside)
            outside_target = outside_root / "file.txt"
            outside_target.write_text("outside")
            moved_parent = root / "nested-moved"
            owner = target.stat()
            real_open_parent = editor._open_parent

            def swap_after_open(path):
                parent_fd, leaf = real_open_parent(path)
                parent.rename(moved_parent)
                parent.symlink_to(outside_root, target_is_directory=True)
                return parent_fd, leaf

            with patch.object(editor, "ALLOWED_ROOTS", (root,)), patch.object(editor, "_open_parent", side_effect=swap_after_open):
                editor.write_atomic(
                    target, b"updated", owner,
                    expected_sha256=hashlib.sha256(b"inside").hexdigest(),
                )
            self.assertEqual(outside_target.read_text(), "outside")
            self.assertEqual((moved_parent / "file.txt").read_text(), "updated")

    def test_path_resolution_and_text_loading_enforce_workspace_and_file_limits(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            with patch.object(editor, "ALLOWED_ROOTS", (root,)), patch.object(editor, "WORKSPACE_ROOT", root):
                self.assertEqual(editor.resolve_allowed_path("nested/file.txt"), root / "nested/file.txt")
                for path in (root / ".npmrc", root / "private.key", Path(outside) / "file.txt"):
                    with self.subTest(path=path), self.assertRaises(ValueError):
                        editor.resolve_allowed_path(str(path))
                target = root / "good.txt"
                target.write_bytes(b"one\r\ntwo")
                raw, text, newline = editor.load_text(target)
                self.assertEqual((raw, text, newline), (b"one\r\ntwo", "one\r\ntwo", "\r\n"))
                with patch.object(editor, "MAX_FILE_BYTES", 3):
                    with self.assertRaisesRegex(ValueError, "edit limit"):
                        editor.load_text(target)
                target.write_bytes(b"\xff")
                with self.assertRaises(UnicodeDecodeError):
                    editor.load_text(target)

    def test_short_revisions_match_full_hashes_and_prefixes(self):
        digest = hashlib.sha256(b"file").hexdigest()
        self.assertTrue(editor.matches_revision(digest, digest))
        self.assertTrue(editor.matches_revision(digest[:editor.REVISION_LENGTH], digest))
        self.assertFalse(editor.matches_revision("bad", digest))

    def test_read_lines_validates_range_and_formats_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes.txt"
            target.write_text("first\nsecond\nthird\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                output = editor.read_file_lines(str(target), 2, 1)
                self.assertIn("showing: 2-2", output)
                self.assertIn("2: second", output)
                for args in ((str(root / "missing"),), (str(target), 0, 1), (str(target), 1, 0)):
                    with self.subTest(args=args), self.assertRaises(ValueError):
                        editor.read_file_lines(*args)

    def test_search_filters_sensitive_binary_symlink_and_excluded_entries(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (root / "a.txt").write_text("needle here\n")
            (root / ".env").write_text("needle secret\n")
            (root / "binary.dat").write_bytes(b"needle\0binary")
            (root / "bad.txt").write_bytes(b"\xff")
            (root / "build").mkdir()
            (root / "build/generated.txt").write_text("needle generated")
            (root / "escape.txt").symlink_to(Path(outside) / "secret.txt")
            (Path(outside) / "secret.txt").write_text("needle private")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                result = json.loads(editor.search_files(str(root), "needle", max_results=1))
                self.assertEqual(len(result["results"]), 1)
                self.assertTrue(result["truncated"])
                self.assertEqual(result["results"][0]["path"], str(root / "a.txt"))
                for query, limit, search_root in (("", 1, str(root)), ("x", 0, str(root)), ("x", 1, str(root / "missing"))):
                    with self.subTest(query=query, limit=limit), self.assertRaises(ValueError):
                        editor.search_files(search_root, query, max_results=limit)

    def test_search_scan_limit_returns_a_truncated_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("nothing")
            (root / "two.txt").write_text("needle")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)), patch.object(editor, "MAX_SEARCH_FILES", 1):
                result = json.loads(editor.search_files(str(root), "needle"))
        self.assertTrue(result["truncated"])
        self.assertIn("Scan limit", result["error"])

    def test_search_completes_patterns_and_skips_large_binary_and_unreadable_files(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (root / "nested").mkdir()
            (root / "nested/matches.txt").write_text("\n".join(["needle"] * 7))
            (root / "not-matched.bin").write_text("needle")
            (root / "binary.txt").write_bytes(b"needle\0binary")
            (root / "nested/invalid.txt").write_bytes(b"\xff")
            (root / "nested/large.txt").write_text("needle" + "x" * 100)
            (root / "linked.txt").symlink_to(Path(outside) / "private.txt")
            (root / "linked-dir").symlink_to(Path(outside), target_is_directory=True)
            (Path(outside) / "private.txt").write_text("needle")
            real_file_stat = editor.file_stat
            unreadable = root / "nested" / "unreadable.txt"
            unreadable.write_text("needle")

            def stat_with_unreadable(path):
                if path == unreadable:
                    raise OSError("raced out")
                return real_file_stat(path)

            with patch.object(editor, "ALLOWED_ROOTS", (root,)), \
                 patch.object(editor, "file_stat", stat_with_unreadable), \
                 patch.object(editor, "MAX_FILE_BYTES", 60):
                result = json.loads(editor.search_files(str(root), "needle", pattern="**/*.txt"))
            self.assertFalse(result["truncated"])
            self.assertEqual(len(result["results"]), 1)
            self.assertEqual(result["results"][0]["matches"], 7)
            self.assertEqual(len(result["results"][0]["lines"]), 5)

    def test_replace_file_lines_supports_short_revision_insertions_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "lines.txt"
            target.write_text("one\ntwo\nthree\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                changed = editor.replace_file_lines(str(target), 2, 2, "TWO", digest[:12])
                self.assertIn("Edit succeeded.", changed)
                self.assertIn("\n@@ -1,3 +1,3 @@\n", changed)
                self.assertNotIn(r"\n", changed)
                self.assertEqual(target.read_text(), "one\nTWO\nthree\n")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                editor.replace_file_lines(str(target), 2, 1, "inserted", digest)
                self.assertEqual(target.read_text(), "one\ninserted\nTWO\nthree\n")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                stale = json.loads(editor.replace_file_lines(str(target), 1, 1, "x", "wrong"))
                self.assertEqual(stale["code"], "stale_hash")
                target.write_text("without final newline")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                editor.replace_file_lines(str(target), 1, 1, "still no newline", digest)
                self.assertEqual(target.read_text(), "still no newline")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                for start, end in ((0, 0), (6, 5), (2, 0)):
                    with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                        editor.replace_file_lines(str(target), start, end, "x", digest)
                with self.assertRaisesRegex(ValueError, "Not an existing regular file"):
                    editor.replace_file_lines(str(root), 1, 0, "x", digest)
                with patch.object(editor, "MAX_FILE_BYTES", 40):
                    with self.assertRaisesRegex(ValueError, "exceed"):
                        editor.replace_file_lines(str(target), 1, 1, "x" * 50, digest)

    def test_replace_text_reports_conflicts_and_replaces_exact_or_whitespace_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "text.txt"
            target.write_bytes(b"before\r\n    old\r\nold\r\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                with self.assertRaises(ValueError):
                    editor.replace_text(str(target), "", "new", digest)
                with self.assertRaisesRegex(ValueError, "short revision"):
                    editor.replace_text(str(target), "old", "new")
                with self.assertRaisesRegex(ValueError, "12 characters"):
                    editor.replace_text(str(target), "old", "new", revision="bad")
                stale = json.loads(editor.replace_text(str(target), "old", "new", "bad"))
                self.assertEqual(stale["code"], "stale_hash")
                missing = json.loads(editor.replace_text(str(target), "absent text", "new", digest))
                self.assertEqual(missing["code"], "no_match")
                ambiguous = json.loads(editor.replace_text(str(target), "old", "new", digest))
                self.assertEqual(ambiguous["code"], "ambiguous_match")
                replaced = editor.replace_text(str(target), "old", "new", revision=digest[:12], replace_all=True)
                self.assertIn("Matches replaced: 2", replaced)
                self.assertIn("Unified diff:\n", replaced)
                self.assertEqual(target.read_bytes(), b"before\r\n    new\r\nnew\r\n")

    def test_replace_text_preserves_whitespace_tolerant_newlines_and_size_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "text.txt"
            target.write_bytes(b"    old\r\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                result = editor.replace_text(
                    str(target), "old\n", "new", digest, ignore_whitespace=True
                )
                self.assertIn("Edit succeeded.", result)
                self.assertEqual(target.read_bytes(), b"new\r\n")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                with patch.object(editor, "MAX_FILE_BYTES", 5):
                    with self.assertRaisesRegex(ValueError, "exceed"):
                        editor.replace_text(str(target), "new", "much longer", digest)

    def test_replace_text_requires_existing_files_and_preserves_user_supplied_newlines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "text.txt"
            target.write_text("old\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                with self.assertRaisesRegex(ValueError, "Not an existing regular file"):
                    editor.replace_text(str(root / "missing.txt"), "old", "new", "x")
                with self.assertRaisesRegex(ValueError, "Not an existing regular file"):
                    editor.replace_text(str(root), "old", "new", "x")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                editor.replace_text(str(target), "old\n", "new\n", digest)
                self.assertEqual(target.read_text(), "new\n")

    def test_bulk_edit_applies_multiple_files_and_rejects_invalid_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first, second = root / "a.txt", root / "b.txt"
            first.write_text("old\n")
            second.write_text("other old\n")
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                edits = [
                    editor.FileTextEdit(path=str(first), old_text="old", new_text="new", expected_sha256=hashlib.sha256(first.read_bytes()).hexdigest()),
                    editor.FileTextEdit(path=str(second), old_text="old", new_text="new", expected_sha256=hashlib.sha256(second.read_bytes()).hexdigest()),
                ]
                result = editor.bulk_edit(edits)
                self.assertIn("Bulk edit succeeded: 2 file(s) changed.", result)
                self.assertEqual(result.count("Unified diff:"), 2)
                self.assertEqual((first.read_text(), second.read_text()), ("new\n", "other new\n"))
                with self.assertRaisesRegex(ValueError, "at least one"):
                    editor.bulk_edit([])
                with patch.object(editor, "MAX_BULK_FILES", 1), self.assertRaisesRegex(ValueError, "at most 1"):
                    editor.bulk_edit(edits)
                first.write_text("old\n")
                duplicate = editor.FileTextEdit(
                    path=str(first), old_text="old", new_text="new",
                    expected_sha256=hashlib.sha256(first.read_bytes()).hexdigest(),
                )
                with self.assertRaisesRegex(ValueError, "only once"):
                    editor.bulk_edit([duplicate, duplicate])
                missing = editor.FileTextEdit(
                    path=str(root / "missing.txt"), old_text="old", new_text="new",
                    expected_sha256="0" * 64,
                )
                with self.assertRaisesRegex(ValueError, "Not an existing regular file"):
                    editor.bulk_edit([missing])

    def test_bulk_edit_detects_a_file_changed_after_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "a.txt"
            target.write_text("old")
            original_read_at = editor._read_at
            changed = False

            def change_after_staging(parent_fd, leaf, **kwargs):
                nonlocal changed
                if not changed:
                    target.write_text("external change")
                    changed = True
                return original_read_at(parent_fd, leaf, **kwargs)

            edit = editor.FileTextEdit(
                path=str(target), old_text="old", new_text="new",
                expected_sha256=hashlib.sha256(b"old").hexdigest(),
            )
            with patch.object(editor, "ALLOWED_ROOTS", (root,)), \
                 patch.object(editor, "_read_at", side_effect=change_after_staging):
                with self.assertRaisesRegex(RuntimeError, "no files were committed"):
                    editor.bulk_edit([edit])
            self.assertEqual(target.read_text(), "external change")

    def test_bulk_edit_returns_stale_no_match_and_ambiguous_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "data.txt"
            target.write_text("old old")
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                stale = json.loads(editor.bulk_edit([
                    editor.FileTextEdit(path=str(target), old_text="old", new_text="new", expected_sha256="bad")
                ]))
                self.assertEqual(stale["code"], "stale_hash")
                missing = json.loads(editor.bulk_edit([
                    editor.FileTextEdit(path=str(target), old_text="nope", new_text="new", expected_sha256=digest)
                ]))
                self.assertEqual(missing["code"], "no_match")
                ambiguous = json.loads(editor.bulk_edit([
                    editor.FileTextEdit(path=str(target), old_text="old", new_text="new", expected_sha256=digest)
                ]))
                self.assertEqual(ambiguous["code"], "ambiguous_match")
                with patch.object(editor, "MAX_BULK_INPUT_BYTES", 2):
                    with self.assertRaisesRegex(ValueError, "20 MB"):
                        editor.bulk_edit([
                            editor.FileTextEdit(path=str(target), old_text="old", new_text="new", expected_sha256=digest)
                        ])
                target.write_text("old")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                with patch.object(editor, "MAX_FILE_BYTES", 3):
                    with self.assertRaisesRegex(ValueError, "exceed"):
                        editor.bulk_edit([
                            editor.FileTextEdit(path=str(target), old_text="old", new_text="longer", expected_sha256=digest)
                        ])

    def test_bulk_edit_rolls_back_a_partially_committed_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [root / "a.txt", root / "b.txt"]
            for path in files:
                path.write_text("old")
            edits = [
                editor.FileTextEdit(path=str(path), old_text="old", new_text="new", expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                for path in files
            ]
            real_replace = os.replace
            calls = 0

            def fail_second_replace(source, destination, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("commit failed")
                return real_replace(source, destination, **kwargs)

            with patch.object(editor, "ALLOWED_ROOTS", (root,)), patch.object(editor.os, "replace", side_effect=fail_second_replace):
                with self.assertRaisesRegex(OSError, "commit failed"):
                    editor.bulk_edit(edits)
            self.assertEqual([path.read_text() for path in files], ["old", "old"])

    def test_file_and_directory_creation_validate_paths_and_preserve_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(editor, "ALLOWED_ROOTS", (root,)):
                with self.assertRaisesRegex(ValueError, "Parent directory"):
                    editor.create_file(str(root / "missing/file.txt"), "text")
                with patch.object(editor, "MAX_FILE_BYTES", 1), self.assertRaisesRegex(ValueError, "edit limit"):
                    editor.create_file(str(root / "large.txt"), "too long")
                created = json.loads(editor.create_file(str(root / "new.txt"), "new"))
                self.assertEqual(created["bytes"], 3)
                with self.assertRaisesRegex(ValueError, "already exists"):
                    editor.create_file(str(root / "new.txt"), "overwrite")
                with patch.object(editor.os, "geteuid", return_value=0), patch.object(editor, "preserve_owner") as owner:
                    editor.create_file(str(root / "root-owned.txt"), "ok")
                owner.assert_called_once()

                nested = json.loads(editor.create_directory(str(root / "a/b/c")))
                self.assertTrue(Path(nested["path"]).is_dir())
                with patch.object(editor.os, "geteuid", return_value=0), patch.object(editor.os, "fchown") as chown, \
                     patch.object(editor.os, "fchmod") as chmod:
                    editor.create_directory(str(root / "owned/child"))
                self.assertEqual(chown.call_count, 2)
                self.assertEqual(chmod.call_count, 2)
                with self.assertRaises(ValueError):
                    editor.create_directory(str(root / "new.txt"))

    def test_service_entrypoint_starts_fastmcp_over_streamable_http(self):
        with patch.object(editor.FastMCP, "run") as run, patch.object(sys, "argv", [str(editor.__file__)]):
            runpy.run_path(str(editor.__file__), run_name="__main__")
        run.assert_called_once_with(transport="streamable-http")

