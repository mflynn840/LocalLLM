from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CadDeliveryContract(unittest.TestCase):
    def test_parametric_cad_source_exists(self):
        self.assertTrue(any((ROOT / "src").rglob("*.scad")) or any((ROOT / "src").rglob("*.py")))

    def test_printable_component_meshes_exist(self):
        self.assertTrue(list((ROOT / "output/stl").glob("*.stl")))

    def test_required_assembly_and_bom_exist(self):
        self.assertTrue((ROOT / "output/stl/assembly.stl").is_file())
        self.assertTrue((ROOT / "bom/fasteners.csv").is_file())

    def test_validation_report_exists(self):
        self.assertTrue((ROOT / "reports/geometry_validation.json").is_file())

    def test_drawing_and_exploded_render_exist(self):
        self.assertTrue(list((ROOT / "output/drawings").glob("*.pdf")))
        self.assertTrue(any((ROOT / "output/renders").glob("*exploded*")))


if __name__ == "__main__":
    unittest.main()
