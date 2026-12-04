import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE = Path(__file__).resolve().parents[1] / "services/openhands/openhands_capabilities.py"
spec = importlib.util.spec_from_file_location("openhands_capabilities", MODULE)
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)


class CapabilityTests(unittest.TestCase):
    def test_python_import_graph_reports_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("import b\n")
            (root / "b.py").write_text("import a\n")
            report = cap.dependency_graph(root)
        self.assertEqual(len(report["cycles"]), 1)

    def test_complexity_ranks_branching_function(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.py").write_text("def simple(x):\n return x\ndef branch(x):\n if x:\n  for y in x:\n   pass\n")
            report = cap.complexity(root, 10)
        self.assertEqual(report["shown"][0]["name"], "branch")
        self.assertGreater(report["shown"][0]["cyclomatic_estimate"], 1)

    def test_duplicate_functions_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = "def same(x):\n    value = x + 1\n    return value\n"
            (root / "a.py").write_text(source)
            (root / "b.py").write_text(source)
            report = cap.duplicates(root, 2)
        self.assertEqual(report["count"], 1)

    def test_quaternion_normalizes_and_converts_identity(self):
        result = cap.quaternion(0, 0, 0, 4)
        self.assertEqual(result["normalized_xyzw"], [0, 0, 0, 1])
        self.assertEqual(result["euler_rpy_radians"], [0, 0, 0])

    def test_zero_quaternion_is_rejected(self):
        with self.assertRaises(ValueError):
            cap.quaternion(0, 0, 0, 0)

    def test_csv_reports_missing_and_class_distribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            path.write_text("label,value\na,1\nb,\na,3\n")
            result = cap.csv_inspect(path, 10, "label")
        self.assertEqual(result["rows"], 3)
        self.assertEqual(result["class_distribution"], {"a": 2, "b": 1})
        self.assertEqual(result["missing_values"], {"value": 1})

    def test_notebook_inspection_never_executes_code_and_summarizes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "analysis.ipynb"
            path.write_text('{"nbformat":4,"nbformat_minor":5,"cells":['
                            '{"cell_type":"code","source":["raise RuntimeError()\\n"],'
                            '"execution_count":2,"outputs":[{"output_type":"stream"}]},'
                            '{"cell_type":"markdown","source":"# Notes"}]}')
            result = cap.notebook_inspect(path, 10)
        self.assertEqual(result["cell_types"], {"code": 1, "markdown": 1})
        self.assertEqual(result["code_cells_with_outputs"], 1)
        self.assertFalse(result["executed"])

    def test_notebook_rejects_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.ipynb"
            path.write_text("not json")
            with self.assertRaisesRegex(ValueError, "Invalid notebook JSON"):
                cap.notebook_inspect(path, 10)

    def test_benchmark_uses_argument_array_and_reports_failures(self):
        result = cap.benchmark(["python3", "-c", "raise SystemExit(4)"], 1, 10)
        self.assertFalse(result["all_passed"])
        self.assertEqual(result["runs"][0]["exit_code"], 4)

    def test_metrics_computes_confusion_and_macro_f1(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "predictions.csv"
            path.write_text("truth,prediction\na,a\na,b\nb,b\n")
            result = cap.classification_metrics(path, "truth", "prediction")
        self.assertEqual(result["accuracy"], 2 / 3)
        self.assertEqual(result["confusion_matrix"]["rows_actual_columns_predicted"]["a"]["b"], 1)
        self.assertGreater(result["macro_f1"], 0)

    def test_split_check_finds_group_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "splits.csv"
            path.write_text("id,split\n1,train\n1,test\n2,train\n")
            result = cap.split_check(path, "id", "split")
        self.assertFalse(result["passed"])
        self.assertEqual(result["leakage_count"], 1)

    def test_iq_inspection_reports_power_without_inventing_snr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "iq.csv"
            path.write_text("I,Q\n1,0\n-1,0\n")
            result = cap.iq_inspect(path, "I", "Q", 48000)
        self.assertEqual(result["mean_power"], 1)
        self.assertIn("SNR requires", result["warning"])


if __name__ == "__main__":
    unittest.main()
