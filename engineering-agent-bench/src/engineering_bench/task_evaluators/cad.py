"""Data-only mesh checks and explicit review requirements for the CAD task."""

from __future__ import annotations

import csv
import json
import math
import struct
from collections import Counter
from pathlib import Path
from typing import Any, cast


def _triangles(path: Path) -> list[tuple[tuple[float, float, float], ...]]:
    data = path.read_bytes()
    if not data or len(data) > 256 * 1024 * 1024:
        raise ValueError("STL is empty or exceeds the 256 MiB limit")
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if count and len(data) == 84 + count * 50:
            result = []
            for i in range(count):
                values = struct.unpack_from("<12fH", data, 84 + i * 50)
                vertex_values = values[3:12]
                result.append(
                    tuple(
                        (
                            float(vertex_values[j]),
                            float(vertex_values[j + 1]),
                            float(vertex_values[j + 2]),
                        )
                        for j in (0, 3, 6)
                    )
                )
            return result
    text = data.decode("utf-8", errors="strict")
    vertices: list[tuple[float, float, float]] = []
    for line in text.splitlines():
        fields = line.strip().split()
        if fields and fields[0].lower() == "vertex":
            if len(fields) != 4:
                raise ValueError("malformed STL vertex")
            coords = [float(value) for value in fields[1:]]
            point = (coords[0], coords[1], coords[2])
            if not all(math.isfinite(value) for value in point):
                raise ValueError("non-finite STL coordinate")
            vertices.append(point)  # type: ignore[arg-type]
    if not vertices or len(vertices) % 3:
        raise ValueError("ASCII STL has no complete triangle list")
    return [tuple(vertices[i : i + 3]) for i in range(0, len(vertices), 3)]


def _mesh_stats(triangles: list[tuple[tuple[float, float, float], ...]]) -> dict[str, Any]:
    points = [point for triangle in triangles for point in triangle]
    if not points or not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("mesh contains no points or non-finite coordinates")
    bounds = [[min(p[axis] for p in points), max(p[axis] for p in points)] for axis in range(3)]
    edge_counts: Counter[tuple[tuple[int, int, int], tuple[int, int, int]]] = Counter()
    signed_volume = 0.0
    degenerate = 0
    for triangle in triangles:
        a, b, c = triangle
        ab = tuple(b[i] - a[i] for i in range(3))
        ac = tuple(c[i] - a[i] for i in range(3))
        cross = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        area_twice = math.sqrt(sum(value * value for value in cross))
        if area_twice < 1e-10:
            degenerate += 1
        signed_volume += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            + a[1] * (b[2] * c[0] - b[0] * c[2])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
        for i in range(3):
            first = cast(
                tuple[int, int, int], tuple(round(value * 100000) for value in triangle[i])
            )
            second = cast(
                tuple[int, int, int],
                tuple(round(value * 100000) for value in triangle[(i + 1) % 3]),
            )
            edge = (first, second) if first <= second else (second, first)
            edge_counts[edge] += 1
    return {
        "triangle_count": len(triangles),
        "bounds_mm_assumed": bounds,
        "dimensions_mm_assumed": [high - low for low, high in bounds],
        "volume_mm3_assumed": abs(signed_volume),
        "watertight": bool(edge_counts) and all(count == 2 for count in edge_counts.values()),
        "non_manifold_edges": sum(count != 2 for count in edge_counts.values()),
        "degenerate_triangles": degenerate,
    }


def _ray_hits_x(
    triangles: list[tuple[tuple[float, float, float], ...]], y: float, z: float, x_limit: float
) -> int:
    """Count unique positive-x ray intersections before x_limit."""
    minimum_x = min(point[0] for triangle in triangles for point in triangle) - 1.0
    origin = (minimum_x, y, z)
    direction = (1.0, 0.0, 0.0)
    hits: list[float] = []
    for triangle in triangles:
        v0, v1, v2 = triangle
        edge1 = tuple(v1[i] - v0[i] for i in range(3))
        edge2 = tuple(v2[i] - v0[i] for i in range(3))
        h = (
            direction[1] * edge2[2] - direction[2] * edge2[1],
            direction[2] * edge2[0] - direction[0] * edge2[2],
            direction[0] * edge2[1] - direction[1] * edge2[0],
        )
        determinant = sum(edge1[i] * h[i] for i in range(3))
        if abs(determinant) < 1e-10:
            continue
        inverse = 1.0 / determinant
        s = tuple(origin[i] - v0[i] for i in range(3))
        u = inverse * sum(s[i] * h[i] for i in range(3))
        if u < -1e-8 or u > 1 + 1e-8:
            continue
        q = (
            s[1] * edge1[2] - s[2] * edge1[1],
            s[2] * edge1[0] - s[0] * edge1[2],
            s[0] * edge1[1] - s[1] * edge1[0],
        )
        v = inverse * q[0]
        if v < -1e-8 or u + v > 1 + 1e-8:
            continue
        distance = inverse * sum(edge2[i] * q[i] for i in range(3))
        x = minimum_x + distance
        if distance > 1e-8 and x < x_limit:
            hits.append(x)
    unique = sorted({round(value, 5) for value in hits})
    return len(unique)


def _inside_mesh(
    triangles: list[tuple[tuple[float, float, float], ...]], x: float, y: float, z: float
) -> bool:
    return _ray_hits_x(triangles, y, z, x) % 2 == 1


def _mounting_pattern_valid(triangles: list[tuple[tuple[float, float, float], ...]]) -> bool:
    stats = _mesh_stats(triangles)
    bounds = stats["bounds_mm_assumed"]
    if bounds[0][0] > -82 or bounds[0][1] < 82 or bounds[1][0] > -52 or bounds[1][1] < 52:
        return False
    z_mid = (bounds[2][0] + bounds[2][1]) / 2
    for x in (-80.0, 80.0):
        for y in (-50.0, 50.0):
            # A small offset avoids ray coincidence with a triangulation edge.
            y_sample = y + 0.071
            if _inside_mesh(triangles, x, y_sample, z_mid):
                return False
            if not _inside_mesh(triangles, x + 1.9, y_sample, z_mid):
                return False
    return True


def _criterion(
    criterion_id: str,
    passed: bool,
    max_points: float,
    reason: str,
    measurements: dict[str, Any] | None = None,
    *,
    status: str | None = None,
) -> dict[str, Any]:
    resolved = status or ("pass" if passed else "fail")
    return {
        "id": criterion_id,
        "max_points": max_points,
        "awarded_points": max_points if resolved == "pass" else 0,
        "status": resolved,
        "failure": None if resolved == "pass" else reason,
        "measurements": measurements or {},
    }


def evaluate(task: Any, snapshot: Path, directory: Path) -> dict[str, Any]:
    """Measure exported mesh files; source code and CAD macros are never executed here."""
    source_root = snapshot / "src"
    source_files = (
        [
            path
            for path in source_root.rglob("*")
            if path.is_file() and path.suffix.lower() in {".py", ".scad"}
        ]
        if source_root.is_dir()
        else []
    )
    stl_dir = snapshot / "output/stl"
    stl_files = sorted(stl_dir.glob("*.stl")) if stl_dir.is_dir() else []
    meshes: dict[str, dict[str, Any]] = {}
    parsed: dict[str, list[tuple[tuple[float, float, float], ...]]] = {}
    errors: dict[str, str] = {}
    for path in stl_files:
        try:
            mesh = _triangles(path)
            parsed[path.name] = mesh
            meshes[path.name] = _mesh_stats(mesh)
        except (OSError, UnicodeError, ValueError, struct.error) as exc:
            errors[path.name] = type(exc).__name__
    valid_meshes = bool(stl_files) and len(meshes) == len(stl_files)
    all_watertight = valid_meshes and all(
        stats["watertight"]
        and stats["volume_mm3_assumed"] > 0
        and stats["degenerate_triangles"] == 0
        for stats in meshes.values()
    )
    all_in_build_volume = valid_meshes and all(
        all(dimension <= 270.0 + 1e-4 for dimension in stats["dimensions_mm_assumed"])
        for stats in meshes.values()
    )
    assembly = meshes.get("assembly.stl")
    assembly_dims = assembly["dimensions_mm_assumed"] if assembly else None
    assembly_fits = bool(
        assembly_dims
        and assembly_dims[0] <= 180.0 + 1e-4
        and assembly_dims[1] <= 120.0 + 1e-4
        and assembly_dims[2] <= 150.0 + 1e-4
    )
    base = parsed.get("base_plate.stl")
    mount_pattern = _mounting_pattern_valid(base) if base else False
    step_files = list((snapshot / "output/step").glob("*.step")) + list(
        (snapshot / "output/step").glob("*.stp")
    )
    drawings = list((snapshot / "output/drawings").glob("*.pdf")) + list(
        (snapshot / "output/drawings").glob("*.svg")
    )
    renders = list((snapshot / "output/renders").glob("*"))
    bom_path = snapshot / "bom/fasteners.csv"
    try:
        with bom_path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        bom_ok = bool(rows) and {"item", "quantity"}.issubset(rows[0])
    except (OSError, csv.Error):
        bom_ok = False
    report_path = snapshot / "reports/geometry_validation.json"
    try:
        report_data = json.loads(report_path.read_text())
        report_ok = isinstance(report_data, dict) and isinstance(report_data.get("parts"), list)
    except (OSError, ValueError):
        report_data, report_ok = {}, False
    criteria = [
        _criterion(
            "parametric_source",
            bool(source_files),
            10,
            "no CadQuery or OpenSCAD source was found",
            {"source_files": len(source_files)},
        ),
        _criterion(
            "stl_integrity",
            valid_meshes,
            12,
            "one or more required STL files are missing or malformed",
            {"parts": len(stl_files), "parse_errors": errors},
        ),
        _criterion(
            "watertight_meshes",
            all_watertight,
            12,
            "one or more STL meshes are open, degenerate, or have non-positive volume",
            {"meshes": meshes},
        ),
        _criterion(
            "print_volume",
            all_in_build_volume,
            8,
            "an individual STL exceeds the 270 mm build volume",
        ),
        _criterion(
            "assembly_envelope",
            assembly_fits,
            10,
            "assembly.stl exceeds the 180 × 120 × 150 mm envelope",
            {"dimensions": assembly_dims},
        ),
        _criterion(
            "mounting_pattern",
            mount_pattern,
            10,
            "base plate does not independently measure four through-holes at the required 160 × 100 mm pattern",
            {"base_plate_found": base is not None},
        ),
        _criterion(
            "step_exports",
            bool(step_files),
            5,
            "no STEP assembly or component exports were found",
            {"files": len(step_files)},
        ),
        _criterion(
            "engineering_drawings",
            bool(drawings),
            5,
            "no PDF or SVG engineering drawing was found",
            {"files": len(drawings)},
        ),
        _criterion(
            "assembly_visuals",
            len(renders) >= 2,
            4,
            "complete and exploded assembly renders are not both present",
            {"files": len(renders)},
        ),
        _criterion(
            "fastener_bom",
            bom_ok,
            4,
            "fastener bill of materials is missing or lacks item/quantity columns",
        ),
        _criterion(
            "geometry_report",
            report_ok,
            5,
            "machine-readable geometry validation report is missing or malformed",
        ),
        _criterion(
            "printability_review",
            False,
            5,
            "support, overhang, and slicer behavior require review",
            status="unverified",
        ),
        _criterion(
            "physical_fit_review",
            False,
            10,
            "physical sensor fit and test-print strength were not measured by the digital evaluator",
            status="unverified",
        ),
    ]
    return {
        "criteria": criteria,
        "verification": "STL files parsed and measured independently; CAD source was not executed",
        "mesh_measurements": meshes,
    }
