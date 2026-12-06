"""Data-only mesh checks and explicit review requirements for the CAD task."""

from __future__ import annotations

import csv
import json
import math
import posixpath
import struct
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, cast
from xml.etree import ElementTree

from ..environment_contract import criterion as environment_criterion

_MAX_3MF_BYTES = 256 * 1024 * 1024
_MODEL_CONTENT_TYPE = "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
_CORE_NAMESPACE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _xml_root(data: bytes) -> ElementTree.Element:
    if b"<!DOCTYPE" in data.upper():
        raise ValueError("DTD declarations are not allowed in a 3MF package")
    return ElementTree.fromstring(data)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _package_target(target: str) -> str:
    # OPC relationships can use an absolute package path or a path relative to
    # the package root. Reject traversal instead of resolving outside the zip.
    normalized = posixpath.normpath(target.lstrip("/"))
    if not target or normalized in ("", ".", "..") or normalized.startswith("../"):
        raise ValueError("invalid model relationship target")
    return normalized


def _inspect_3mf(path: Path) -> dict[str, Any]:
    """Validate a bounded 3MF Core package and count the geometry in its build."""
    if not path.is_file() or path.stat().st_size == 0 or path.stat().st_size > _MAX_3MF_BYTES:
        raise ValueError("3MF file is missing, empty, or exceeds the 256 MiB limit")
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ValueError("3MF package contains duplicate paths")
        if sum(info.file_size for info in infos) > _MAX_3MF_BYTES:
            raise ValueError("3MF uncompressed contents exceed the 256 MiB limit")
        for info in infos:
            if info.flag_bits & 1:
                raise ValueError("encrypted 3MF entries are not supported")
            normalized = posixpath.normpath(info.filename)
            if (
                info.filename.startswith("/")
                or normalized in ("", ".", "..")
                or normalized.startswith("../")
            ):
                raise ValueError("3MF package contains an unsafe path")
        required = {"[Content_Types].xml", "_rels/.rels"}
        if not required.issubset(names):
            raise ValueError("3MF package is missing content types or root relationships")

        content_types = _xml_root(archive.read("[Content_Types].xml"))
        root_relationships = _xml_root(archive.read("_rels/.rels"))
        overrides = {
            item.get("PartName", ""): item.get("ContentType", "")
            for item in content_types
            if _local_name(item.tag) == "Override"
        }
        defaults = {
            item.get("Extension", "").lower(): item.get("ContentType", "")
            for item in content_types
            if _local_name(item.tag) == "Default"
        }
        model_targets = [
            item.get("Target", "")
            for item in root_relationships
            if _local_name(item.tag) == "Relationship"
            and item.get("Type", "").rstrip("/").endswith("/3dmodel")
        ]
        if len(model_targets) != 1:
            raise ValueError("3MF package must have one root model relationship")
        model_path = _package_target(model_targets[0])
        model_content_type = overrides.get("/" + model_path) or defaults.get(
            model_path.rsplit(".", 1)[-1].lower()
        )
        if model_path not in names or model_content_type != _MODEL_CONTENT_TYPE:
            raise ValueError("3MF model part or its content type is missing")

        model = _xml_root(archive.read(model_path))
        if _local_name(model.tag) != "model" or not model.tag.startswith("{" + _CORE_NAMESPACE + "}"):
            raise ValueError("3MF model does not use the 3MF Core namespace")
        unit = model.get("unit", "millimeter")
        if unit != "millimeter":
            raise ValueError("3MF model units must be millimeters")

        resources = next((item for item in model if _local_name(item.tag) == "resources"), None)
        build = next((item for item in model if _local_name(item.tag) == "build"), None)
        if resources is None or build is None:
            raise ValueError("3MF model needs resources and a build section")

        objects: dict[str, tuple[int, list[str]]] = {}
        for obj in resources:
            if _local_name(obj.tag) != "object":
                continue
            object_id = obj.get("id", "")
            if not object_id or object_id in objects:
                raise ValueError("3MF object IDs must be present and unique")
            if not object_id.isdecimal() or int(object_id) < 1:
                raise ValueError("3MF object IDs must be positive integers")
            mesh = next((item for item in obj if _local_name(item.tag) == "mesh"), None)
            components = next((item for item in obj if _local_name(item.tag) == "components"), None)
            if mesh is not None and components is not None:
                raise ValueError("3MF object cannot contain both a mesh and components")
            if mesh is not None:
                vertices = next((item for item in mesh if _local_name(item.tag) == "vertices"), None)
                triangles = next((item for item in mesh if _local_name(item.tag) == "triangles"), None)
                vertex_items = list(vertices) if vertices is not None else []
                triangle_items = list(triangles) if triangles is not None else []
                if not vertex_items or not triangle_items:
                    raise ValueError("3MF mesh must contain vertices and triangles")
                for vertex in vertex_items:
                    for coordinate in ("x", "y", "z"):
                        value = float(vertex.get(coordinate, "nan"))
                        if not math.isfinite(value):
                            raise ValueError("3MF mesh has a non-finite vertex")
                for triangle in triangle_items:
                    indexes = [int(triangle.get(name, "-1")) for name in ("v1", "v2", "v3")]
                    if min(indexes) < 0 or max(indexes) >= len(vertex_items) or len(set(indexes)) != 3:
                        raise ValueError("3MF triangle references invalid vertices")
                objects[object_id] = (len(triangle_items), [])
            elif components is not None:
                references = []
                for item in components:
                    if _local_name(item.tag) != "component":
                        continue
                    if item.get("transform") is not None:
                        transform = [float(value) for value in item.get("transform", "").split()]
                        if len(transform) != 12 or not all(math.isfinite(value) for value in transform):
                            raise ValueError("3MF component has an invalid transform")
                    references.append(item.get("objectid", ""))
                if not references:
                    raise ValueError("3MF component object is empty")
                objects[object_id] = (0, references)
            else:
                raise ValueError("3MF model object has no mesh geometry")

        build_items = [item for item in build if _local_name(item.tag) == "item"]
        if not objects or not build_items:
            raise ValueError("3MF build must reference at least one geometry object")

        def object_triangle_count(object_id: str, active: set[str]) -> int:
            if object_id not in objects:
                raise ValueError("3MF build references a missing object")
            if object_id in active:
                raise ValueError("3MF component references contain a cycle")
            direct_count, references = objects[object_id]
            if direct_count:
                return direct_count
            return sum(object_triangle_count(reference, active | {object_id}) for reference in references)

        built_triangles = 0
        for item in build_items:
            if item.get("objectid", "") not in objects:
                raise ValueError("3MF build item references a missing object")
            if item.get("transform") is not None:
                transform = [float(value) for value in item.get("transform", "").split()]
                if len(transform) != 12 or not all(math.isfinite(value) for value in transform):
                    raise ValueError("3MF build item has an invalid transform")
            built_triangles += object_triangle_count(item.get("objectid", ""), set())
        if built_triangles == 0:
            raise ValueError("3MF build contains no mesh triangles")
        return {
            "model_path": model_path,
            "unit": unit,
            "objects": len(objects),
            "build_items": len(build_items),
            "built_triangles": built_triangles,
            "archive_bytes": path.stat().st_size,
        }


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
    three_mf_path = snapshot / "output/3mf/assembly.3mf"
    try:
        three_mf_measurements = _inspect_3mf(three_mf_path)
        three_mf_ok = True
        three_mf_error = None
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        EOFError,
        NotImplementedError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
    ) as exc:
        three_mf_measurements = {}
        three_mf_ok = False
        three_mf_error = type(exc).__name__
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
            "three_mf_export",
            three_mf_ok,
            6,
            "output/3mf/assembly.3mf is missing or is not a valid millimeter 3MF model with build geometry",
            {**three_mf_measurements, "parse_error": three_mf_error},
        ),
        _criterion(
            "step_exports",
            bool(step_files),
            1,
            "no STEP assembly or component exports were found",
            {"files": len(step_files)},
        ),
        _criterion(
            "engineering_drawings",
            bool(drawings),
            1,
            "no PDF or SVG engineering drawing was found",
            {"files": len(drawings)},
        ),
        _criterion(
            "assembly_visuals",
            len(renders) >= 2,
            2,
            "complete and exploded assembly renders are not both present",
            {"files": len(renders)},
        ),
        _criterion(
            "fastener_bom",
            bom_ok,
            2,
            "fastener bill of materials is missing or lacks item/quantity columns",
        ),
        _criterion(
            "geometry_report",
            report_ok,
            1,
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
    criteria.append(environment_criterion(task, snapshot, directory))
    return {
        "criteria": criteria,
        "verification": "STL meshes and the 3MF package were parsed and measured independently; CAD source was not executed",
        "mesh_measurements": meshes,
    }
