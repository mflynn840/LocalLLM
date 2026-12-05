"""Boundary and CLI dispatch coverage for the OpenHands inspection tools."""

from __future__ import annotations

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from tests.support import load_repo_module


cap = load_repo_module("openhands_capabilities_edges", "services", "openhands", "openhands_capabilities.py")


class CapabilityEdgeTests(unittest.TestCase):
    def test_emit_environment_and_git_diff_format_safe_summaries(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            cap.emit({"path": Path("relative/file")})
        self.assertIn('"path": "relative/file"', output.getvalue())
        with patch.object(cap.importlib.util, "find_spec", side_effect=lambda name: object() if name == "present" else None):
            self.assertEqual(cap.environment(["present", "missing"])["packages"], {"present": True, "missing": False})
        results = [
            type("Result", (), {"stdout": "diff stat", "stderr": "first error", "returncode": 1})(),
            type("Result", (), {"stdout": "whitespace", "stderr": "second error", "returncode": 2})(),
        ]
        with tempfile.TemporaryDirectory() as tmp, patch.object(cap.subprocess, "run", side_effect=results):
            diff = cap.git_diff(Path(tmp))
        self.assertEqual(diff["errors"], "first error")
        self.assertEqual(diff["whitespace_exit_code"], 2)

    def test_repo_tree_filters_secrets_symlinks_and_unshown_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("pass\n")
            (root / "b.py").write_text("pass\n")
            (root / ".env").write_text("secret")
            (root / "private.key").write_text("secret")
            (root / "linked.py").symlink_to(root / "a.py")
            result = cap.repo_tree(root, 1)
        self.assertEqual(result["files_shown"], 1)
        self.assertTrue(result["truncated"])
        self.assertGreaterEqual(result["skipped_or_unshown"], 4)
        self.assertNotIn(".env", json.dumps(result))

    def test_repo_tree_counts_entries_that_disappear_during_stat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / "gone.py"
            entry.write_text("pass")
            real_stat = Path.stat

            def raced_stat(path, *args, **kwargs):
                if path == entry and kwargs.get("follow_symlinks", True):
                    raise OSError("removed during scan")
                return real_stat(path, *args, **kwargs)

            with patch.object(cap.Path, "stat", raced_stat):
                result = cap.repo_tree(root, 10)
        self.assertEqual(result["skipped_or_unshown"], 1)

    def test_python_sources_excludes_virtualenvs_caches_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("pass")
            (root / "venv").mkdir()
            (root / "venv/hidden.py").write_text("pass")
            (root / "__pycache__").mkdir()
            (root / "__pycache__/hidden.py").write_text("pass")
            (root / "link.py").symlink_to(root / "app.py")
            self.assertEqual(cap.python_sources(root), [root / "app.py"])

    def test_dependency_graph_reports_parse_errors_and_relative_import_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "pkg"
            package.mkdir()
            (package / "__init__.py").write_text("")
            (package / "mod.py").write_text("from . import child\n")
            (package / "child.py").write_text("VALUE = 1\n")
            (root / "broken.py").write_text("def broken(:\n")
            graph = cap.dependency_graph(root)
        self.assertTrue(graph["graph"])
        self.assertEqual(graph["parse_errors"][0]["path"], "broken.py")

    def test_dependency_graph_ignores_external_imports_and_empty_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "external.py").write_text("import json\nfrom pathlib import Path\n")
            report = cap.dependency_graph(root)
            empty = root / "empty"
            empty.mkdir()
            empty_report = cap.dependency_graph(empty)
        self.assertEqual(report["edges"], 0)
        self.assertEqual(empty_report["source_count"], 0)

    def test_complexity_skips_unparseable_files_and_reports_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.py").write_text("if :\n")
            (root / "functions.py").write_text(
                "def one():\n    return 1\n"
                "def two(value):\n    if value:\n        return 2\n    return 0\n"
            )
            result = cap.complexity(root, 1)
        self.assertEqual(result["function_count"], 2)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["shown"][0]["name"], "two")

    def test_duplicates_skips_unparseable_files_and_honors_minimum_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = "def repeated(value):\n    result = value + 1\n    return result\n"
            (root / "a.py").write_text(source)
            (root / "b.py").write_text(source)
            (root / "bad.py").write_text("def broken(:\n")
            self.assertEqual(cap.duplicates(root, 2)["count"], 1)
            self.assertEqual(cap.duplicates(root, 4)["count"], 0)

    def test_logs_counts_both_patterns_and_limits_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.log"
            path.write_text("warning: slow\nERROR: failed\nordinary\n")
            result = cap.logs(path, 1)
        self.assertEqual(result["counts"], {"warning": 1, "error": 1})
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["matches"]), 1)

    def test_csv_rejects_missing_header_or_class_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.csv"
            path.write_text("")
            with self.assertRaisesRegex(ValueError, "header row"):
                cap.csv_inspect(path, 5, None)
            path.write_text("truth,prediction\na,a\n")
            with self.assertRaisesRegex(ValueError, "not present"):
                cap.csv_inspect(path, 5, "other")

    def test_csv_sample_limit_and_optional_class_distribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.csv"
            path.write_text("truth,value\na,1\nb,2\n")
            limited = cap.csv_inspect(path, 1, None)
            complete = cap.csv_inspect(path, 10, "truth")
        self.assertTrue(limited["sample_truncated"])
        self.assertIsNone(limited["class_distribution"])
        self.assertFalse(complete["sample_truncated"])

    def test_notebook_rejects_invalid_shapes_cells_sources_and_outputs(self):
        cases = (
            ("[]", "JSON object with a cells array"),
            ('{"cells":null}', "JSON object with a cells array"),
            ('{"cells":[null]}', "cell 0 must be an object"),
            ('{"cells":[{"cell_type":"chart"}]}', "unsupported cell_type"),
            ('{"cells":[{"cell_type":"code","source":3}]}', "source must be a string"),
            ('{"cells":[{"cell_type":"code","outputs":{}}]}', "outputs must be an array"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.ipynb"
            for raw, message in cases:
                with self.subTest(message=message):
                    path.write_text(raw)
                    with self.assertRaisesRegex(ValueError, message):
                        cap.notebook_inspect(path, 10)

    def test_notebook_summarizes_raw_cells_and_marks_limited_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cells.ipynb"
            path.write_text(json.dumps({"cells": [
                {"cell_type": "raw", "source": ["one\n", "two"]},
                {"cell_type": "markdown", "source": "notes"},
            ]}))
            result = cap.notebook_inspect(path, 1)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["cell_types"], {"raw": 1, "markdown": 1})
        self.assertEqual(result["shown_cells"][0]["source_lines"], 2)

    def test_image_helpers_report_missing_pillow_and_compare_mocked_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            left, right = Path(tmp) / "left.png", Path(tmp) / "right.png"
            left.touch()
            right.touch()
            with patch.object(cap.importlib.util, "find_spec", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "requires Pillow"):
                    cap.image_info(left)
                with self.assertRaisesRegex(RuntimeError, "requires Pillow"):
                    cap.compare_images(left, right)

            class FakeImage:
                format = "PNG"
                mode = "RGB"

                def __init__(self, size=(2, 1)):
                    self.size = size

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

                def getbands(self):
                    return ("R", "G", "B")

                def verify(self):
                    return None

                def convert(self, _mode):
                    return self

            fake_pil = ModuleType("PIL")
            mismatch = {"enabled": False}
            fake_pil.Image = SimpleNamespace(open=lambda path: FakeImage(
                (3, 1) if mismatch["enabled"] and path == right else (2, 1)
            ))
            fake_diff = SimpleNamespace(getextrema=lambda: ((0, 0), (0, 0), (0, 0)))
            fake_pil.ImageChops = SimpleNamespace(difference=lambda _a, _b: fake_diff)
            fake_pil.ImageStat = SimpleNamespace(Stat=lambda _diff: SimpleNamespace(mean=[0, 0, 0]))
            with patch.object(cap.importlib.util, "find_spec", return_value=object()), \
                 patch.dict("sys.modules", {"PIL": fake_pil}):
                info = cap.image_info(left)
                self.assertEqual(info["size"], [2, 1])
                comparison = cap.compare_images(left, right)
                mismatch["enabled"] = True
                with self.assertRaisesRegex(ValueError, "dimensions differ"):
                    cap.compare_images(left, right)
            self.assertTrue(comparison["identical"])

    def test_classification_metrics_covers_zero_precision_recall_and_empty_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metrics.csv"
            path.write_text("truth,prediction\na,b\nb,b\n")
            result = cap.classification_metrics(path, "truth", "prediction")
            self.assertEqual(result["per_class"]["a"]["f1"], 0)
            path.write_text("truth,prediction\n")
            with self.assertRaisesRegex(ValueError, "No labeled rows"):
                cap.classification_metrics(path, "truth", "prediction")
            path.write_text("truth,other\na,a\n")
            with self.assertRaisesRegex(ValueError, "must contain columns"):
                cap.classification_metrics(path, "truth", "prediction")
            path.write_text("truth,prediction\na,\n")
            with self.assertRaisesRegex(ValueError, "Empty truth or prediction"):
                cap.classification_metrics(path, "truth", "prediction")

    def test_split_and_iq_validations_cover_empty_and_invalid_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            path.write_text("id,split\n,train\n")
            with self.assertRaisesRegex(ValueError, "Missing ID or split"):
                cap.split_check(path, "id", "split")
            with self.assertRaisesRegex(ValueError, "must contain columns"):
                cap.split_check(path, "missing", "split")
            path.write_text("I,Q\nnot-a-number,0\n")
            with self.assertRaisesRegex(ValueError, "Invalid I/Q sample"):
                cap.iq_inspect(path, "I", "Q", None)
            path.write_text("I,Q\n")
            with self.assertRaisesRegex(ValueError, "No I/Q samples"):
                cap.iq_inspect(path, "I", "Q", None)
            with self.assertRaisesRegex(ValueError, "must contain I/Q columns"):
                cap.iq_inspect(path, "missing", "Q", None)

    def test_benchmark_requires_a_command_and_quaternion_handles_gimbal_pitch(self):
        with self.assertRaisesRegex(ValueError, "Provide a command"):
            cap.benchmark([], 1, 1)
        result = cap.quaternion(0, 1, 0, 1e-12)
        self.assertTrue(math.isfinite(result["euler_rpy_radians"][1]))

    def test_cli_dispatches_each_command_and_handles_validation_errors(self):
        routes = (
            ("tree", "repo_tree", []), ("deps", "dependency_graph", []),
            ("complexity", "complexity", []), ("duplicates", "duplicates", []),
            ("environment", "environment", []), ("logs", "logs", ["input.log"]),
            ("diff", "git_diff", []), ("csv", "csv_inspect", ["input.csv"]),
            ("notebook", "notebook_inspect", ["input.ipynb"]),
            ("image", "image_info", ["input.png"]),
            ("image-compare", "compare_images", ["left.png", "right.png"]),
            ("metrics", "classification_metrics", ["input.csv"]),
            ("split-check", "split_check", ["input.csv"]),
            ("iq", "iq_inspect", ["input.csv"]),
            ("benchmark", "benchmark", ["--repeats", "1", "--timeout", "1", "--", "true"]),
            ("quaternion", "quaternion", ["0", "0", "0", "1"]),
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("input.log", "input.csv", "input.ipynb", "input.png", "left.png", "right.png"):
                (root / name).touch()
            for command, helper, arguments in routes:
                with self.subTest(command=command):
                    resolved_args = [str(root / arg) if arg.endswith((".log", ".csv", ".ipynb", ".png")) else arg for arg in arguments]
                    if command in {"tree", "deps", "complexity", "duplicates", "diff"}:
                        resolved_args = [str(root)]
                    if command == "benchmark":
                        result = {"all_passed": False}
                        expected = 1
                    else:
                        result = {"ok": True}
                        expected = 0
                    with patch.object(cap.sys, "argv", ["openhands-cap", command, *resolved_args]), \
                         patch.object(cap, helper, return_value=result), \
                         patch.object(cap, "emit"):
                        self.assertEqual(cap.main(), expected)

            with patch.object(cap.sys, "argv", ["openhands-cap", "tree", "--limit", "0"]), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                cap.main()
            self.assertEqual(error.exception.code, 2)

            invalid_commands = (
                ["complexity", str(root), "--limit", "0"],
                ["duplicates", str(root), "--minimum-lines", "1"],
                ["notebook", str(root / "input.ipynb"), "--limit", "0"],
                ["benchmark", "--repeats", "0", "--", "true"],
                ["benchmark", "--timeout", "0", "--", "true"],
                ["benchmark", "--repeats", "1", "--timeout", "1"],
            )
            for arguments in invalid_commands:
                with self.subTest(arguments=arguments), \
                     patch.object(cap.sys, "argv", ["openhands-cap", *arguments]), \
                     contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as invalid:
                    cap.main()
                self.assertEqual(invalid.exception.code, 2)

            with patch.object(cap.sys, "argv", ["openhands-cap", "benchmark", "--repeats", "1", "--timeout", "1", "--", "true"]), \
                 patch.object(cap, "benchmark", return_value={"all_passed": True}), patch.object(cap, "emit"):
                self.assertEqual(cap.main(), 0)


if __name__ == "__main__":
    unittest.main()
