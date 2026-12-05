from __future__ import annotations

import struct

import pytest

from engineering_bench.task_evaluators.cad import _inside_mesh, _mesh_stats, _triangles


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
