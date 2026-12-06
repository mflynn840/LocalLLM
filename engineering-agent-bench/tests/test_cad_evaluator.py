from __future__ import annotations

import struct
import zipfile

import pytest

from engineering_bench.task_evaluators.cad import (
    _inside_mesh,
    _inspect_3mf,
    _mesh_stats,
    _triangles,
)


def cube_triangles():
    v = [
        (-1.0, -1.0, -1.0),
        (1.0, -1.0, -1.0),
        (1.0, 1.0, -1.0),
        (-1.0, 1.0, -1.0),
        (-1.0, -1.0, 1.0),
        (1.0, -1.0, 1.0),
        (1.0, 1.0, 1.0),
        (-1.0, 1.0, 1.0),
    ]
    faces = [
        (0, 2, 1),
        (0, 3, 2),
        (4, 5, 6),
        (4, 6, 7),
        (0, 1, 5),
        (0, 5, 4),
        (1, 2, 6),
        (1, 6, 5),
        (2, 3, 7),
        (2, 7, 6),
        (3, 0, 4),
        (3, 4, 7),
    ]
    return [tuple(v[index] for index in face) for face in faces]


def write_ascii_stl(path, triangles):
    rows = ["solid cube"]
    for triangle in triangles:
        rows.append("facet normal 0 0 1")
        rows.append("outer loop")
        rows.extend("vertex " + " ".join(map(str, point)) for point in triangle)
        rows.extend(["endloop", "endfacet"])
    rows.append("endsolid cube")
    path.write_text("\n".join(rows))


def write_3mf(path, *, unit="millimeter", triangle="v1=\"0\" v2=\"1\" v3=\"2\""):
    content_types = b'''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>'''
    relationships = b'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>'''
    model = f'''<?xml version="1.0" encoding="UTF-8"?>
<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" unit="{unit}" xml:lang="en-US">
  <resources>
    <object id="1" type="model" name="triangle">
      <mesh>
        <vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/></vertices>
        <triangles><triangle {triangle}/></triangles>
      </mesh>
    </object>
  </resources>
  <build><item objectid="1"/></build>
</model>'''.encode()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("3D/3dmodel.model", model)


def test_ascii_stl_is_measured_and_closed(tmp_path):
    path = tmp_path / "cube.stl"
    write_ascii_stl(path, cube_triangles())
    triangles = _triangles(path)
    stats = _mesh_stats(triangles)
    assert stats["watertight"] is True
    assert stats["dimensions_mm_assumed"] == [2.0, 2.0, 2.0]
    assert stats["volume_mm3_assumed"] == pytest.approx(8.0)
    assert _inside_mesh(triangles, 0, 0, 0) is True
    assert _inside_mesh(triangles, 2, 0, 0) is False


def test_binary_stl_is_parsed(tmp_path):
    path = tmp_path / "triangle.stl"
    header = b"binary stl".ljust(80, b" ")
    vertices = (0, 0, 0, 1, 0, 0, 0, 1, 0)
    path.write_bytes(header + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, *vertices, 0))
    assert len(_triangles(path)) == 1


def test_malformed_stl_fails_closed(tmp_path):
    path = tmp_path / "empty.stl"
    path.write_text("solid empty\nendsolid empty\n")
    with pytest.raises(ValueError):
        _triangles(path)


def test_3mf_export_is_a_valid_millimeter_model_with_build_geometry(tmp_path):
    path = tmp_path / "assembly.3mf"
    write_3mf(path)
    result = _inspect_3mf(path)
    assert result["unit"] == "millimeter"
    assert result["objects"] == 1
    assert result["build_items"] == 1
    assert result["built_triangles"] == 1


def test_3mf_export_rejects_non_millimeter_units_and_bad_triangle_indexes(tmp_path):
    path = tmp_path / "assembly.3mf"
    write_3mf(path, unit="inch")
    with pytest.raises(ValueError, match="millimeters"):
        _inspect_3mf(path)
    write_3mf(path, triangle='v1="0" v2="1" v3="30"')
    with pytest.raises(ValueError, match="invalid vertices"):
        _inspect_3mf(path)
