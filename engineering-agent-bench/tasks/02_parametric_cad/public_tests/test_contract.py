import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


class CadDeliveryContract(unittest.TestCase):
    def test_parametric_cad_source_exists(self):
        self.assertTrue(any((ROOT / "src").rglob("*.scad")) or any((ROOT / "src").rglob("*.py")))

    def test_printable_component_meshes_exist(self):
        self.assertTrue(list((ROOT / "output/stl").glob("*.stl")))

    def test_required_assembly_and_bom_exist(self):
        self.assertTrue((ROOT / "output/stl/assembly.stl").is_file())
        self.assertTrue((ROOT / "bom/fasteners.csv").is_file())

    def test_orca_3mf_export_is_a_valid_package(self):
        path = ROOT / "output/3mf/assembly.3mf"
        self.assertTrue(path.is_file())
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            self.assertIsNone(archive.testzip())
            self.assertIn("[Content_Types].xml", names)
            self.assertIn("_rels/.rels", names)
            root = ElementTree.fromstring(archive.read("_rels/.rels"))
            targets = [
                item.get("Target", "").lstrip("/")
                for item in root
                if item.tag.rsplit("}", 1)[-1] == "Relationship"
                and item.get("Type", "").rstrip("/").endswith("/3dmodel")
            ]
            self.assertEqual(len(targets), 1)
            self.assertIn(targets[0], names)

    def test_validation_report_exists(self):
        self.assertTrue((ROOT / "reports/geometry_validation.json").is_file())

    def test_drawing_and_exploded_render_exist(self):
        self.assertTrue(list((ROOT / "output/drawings").glob("*.pdf")))
        self.assertTrue(any((ROOT / "output/renders").glob("*exploded*")))


if __name__ == "__main__":
    unittest.main()
