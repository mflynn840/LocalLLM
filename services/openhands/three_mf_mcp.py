"""3MF inspection, validation, and multi-part package creation MCP."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import struct
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree import ElementTree as ET

from cad_mcp_common import workspace_output_path, workspace_path

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer


SERVER = MCPServer("Local 3MF Maker")
CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PACKAGE_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
MODEL_REL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
MODEL_CONTENT_TYPE = "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_TOTAL_TRIANGLES = 1_000_000
MAX_TOTAL_VERTICES = 2_000_000
MAX_OBJECTS = 512
MAX_COMPONENT_INSTANCES = 250_000
MAX_MANIFEST_BYTES = 256_000
UNIT_TO_MM = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0,
              "inch": 25.4, "foot": 304.8, "meter": 1000.0}
IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0)
NUMBER_RE = rb"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
STL_VERTEX_RE = re.compile(rb"\bvertex\s+(" + NUMBER_RE + rb")\s+(" + NUMBER_RE + rb")\s+(" + NUMBER_RE + rb")", re.I)
ET.register_namespace("", CORE_NS)


def qname(local: str) -> str:
    return f"{{{CORE_NS}}}{local}"


def _finite_number(value: str, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite number.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be a finite number.")
    return result


def _parse_transform(value: str | None, label: str) -> tuple[float, ...]:
    if not value:
        return IDENTITY
    items = value.split()
    if len(items) != 12:
        raise ValueError(f"{label} must contain exactly 12 3MF transform values.")
    result = tuple(_finite_number(item, label) for item in items)
    determinant = (result[0] * (result[4] * result[8] - result[5] * result[7])
                   - result[1] * (result[3] * result[8] - result[5] * result[6])
                   + result[2] * (result[3] * result[7] - result[4] * result[6]))
    if abs(determinant) < 1e-12:
        raise ValueError(f"{label} must not be singular or nearly singular.")
    return result


def _transform_point(point: tuple[float, float, float], matrix: tuple[float, ...]) -> tuple[float, float, float]:
    x, y, z = point
    # 3MF serializes the first three columns of a row-major 4x4 affine matrix.
    return (x * matrix[0] + y * matrix[3] + z * matrix[6] + matrix[9],
            x * matrix[1] + y * matrix[4] + z * matrix[7] + matrix[10],
            x * matrix[2] + y * matrix[5] + z * matrix[8] + matrix[11])


def _matmul(left: tuple[float, ...], right: tuple[float, ...]) -> tuple[float, ...]:
    a = ((left[0], left[1], left[2], 0.0), (left[3], left[4], left[5], 0.0),
         (left[6], left[7], left[8], 0.0), (left[9], left[10], left[11], 1.0))
    b = ((right[0], right[1], right[2], 0.0), (right[3], right[4], right[5], 0.0),
         (right[6], right[7], right[8], 0.0), (right[9], right[10], right[11], 1.0))
    c = [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    return tuple(c[i][j] for i, j in ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2),
                                       (2, 0), (2, 1), (2, 2), (3, 0), (3, 1), (3, 2)))


def _mesh_bounds(vertices: list[tuple[float, float, float]]) -> dict[str, list[float]] | None:
    if not vertices:
        return None
    return {"min": [min(point[i] for point in vertices) for i in range(3)],
            "max": [max(point[i] for point in vertices) for i in range(3)]}


def _mesh_quality(vertices: list[tuple[float, float, float]], triangles: list[tuple[int, int, int]]) -> dict[str, Any]:
    edges: dict[tuple[int, int], tuple[int, int]] = {}
    volume = 0.0
    for a, b, c in triangles:
        pa, pb, pc = vertices[a], vertices[b], vertices[c]
        volume += (pa[0] * (pb[1] * pc[2] - pb[2] * pc[1])
                   + pa[1] * (pb[2] * pc[0] - pb[0] * pc[2])
                   + pa[2] * (pb[0] * pc[1] - pb[1] * pc[0])) / 6.0
        for start, end in ((a, b), (b, c), (c, a)):
            key = (min(start, end), max(start, end))
            count, balance = edges.get(key, (0, 0))
            edges[key] = (count + 1, balance + (1 if start < end else -1))
    boundary = sum(count == 1 for count, _ in edges.values())
    non_manifold = sum(count > 2 for count, _ in edges.values())
    inconsistent = sum(count == 2 and balance != 0 for count, balance in edges.values())
    closed = bool(triangles) and boundary == 0 and non_manifold == 0 and inconsistent == 0
    return {"boundary_edges": boundary, "non_manifold_edges": non_manifold,
            "inconsistent_orientation_edges": inconsistent, "closed_oriented_shell": closed,
            "signed_volume": volume}


def _index_vertex(vertices: list[tuple[float, float, float]], lookup: dict[tuple[float, float, float], int], point: tuple[float, float, float]) -> int:
    if not all(math.isfinite(value) for value in point):
        raise ValueError("Mesh contains a non-finite coordinate.")
    index = lookup.get(point)
    if index is None:
        index = len(vertices)
        lookup[point] = index
        vertices.append(point)
        if len(vertices) > MAX_TOTAL_VERTICES:
            raise ValueError(f"Mesh exceeds the {MAX_TOTAL_VERTICES}-vertex limit.")
    return index


def _load_stl(path: Path, scale_to_mm: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    raw = path.read_bytes()
    if not raw or len(raw) > 128 * 1024 * 1024:
        raise ValueError(f"STL is empty or exceeds the 128 MiB per-mesh limit: {path.name}")
    vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    lookup: dict[tuple[float, float, float], int] = {}
    count = struct.unpack_from("<I", raw, 80)[0] if len(raw) >= 84 else -1
    if count >= 0 and 84 + count * 50 == len(raw):
        if count > MAX_TOTAL_TRIANGLES:
            raise ValueError(f"STL exceeds the {MAX_TOTAL_TRIANGLES}-triangle limit.")
        for offset in range(84, len(raw), 50):
            values = struct.unpack_from("<12fH", raw, offset)
            face = []
            for i in (3, 6, 9):
                point = tuple(float(values[i + axis]) * scale_to_mm for axis in range(3))
                face.append(_index_vertex(vertices, lookup, point))
            if len(set(face)) != 3:
                raise ValueError("STL contains a degenerate triangle with repeated vertices.")
            triangles.append(tuple(face))
    else:
        face = []
        for match in STL_VERTEX_RE.finditer(raw):
            point = tuple(float(match.group(i)) * scale_to_mm for i in (1, 2, 3))
            face.append(_index_vertex(vertices, lookup, point))
            if len(face) == 3:
                if len(set(face)) != 3:
                    raise ValueError("STL contains a degenerate triangle with repeated vertices.")
                triangles.append(tuple(face))
                if len(triangles) > MAX_TOTAL_TRIANGLES:
                    raise ValueError(f"STL exceeds the {MAX_TOTAL_TRIANGLES}-triangle limit.")
                face = []
        if not triangles or face:
            raise ValueError("STL must be binary STL or ASCII STL with complete vertex triples.")
    if not triangles:
        raise ValueError("STL contains no triangles.")
    return vertices, triangles


def _load_obj(path: Path, scale_to_mm: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if path.stat().st_size <= 0 or path.stat().st_size > 128 * 1024 * 1024:
        raise ValueError(f"OBJ is empty or exceeds the 128 MiB per-mesh limit: {path.name}")
    source_vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    with path.open("r", encoding="utf-8", errors="strict") as stream:
        for line_number, line in enumerate(stream, 1):
            fields = line.strip().split()
            if not fields or fields[0].startswith("#"):
                continue
            if fields[0] == "v":
                if len(fields) < 4:
                    raise ValueError(f"OBJ vertex line {line_number} needs x, y, and z coordinates.")
                point = tuple(_finite_number(value, f"OBJ line {line_number}") * scale_to_mm for value in fields[1:4])
                source_vertices.append(point)
                if len(source_vertices) > MAX_TOTAL_VERTICES:
                    raise ValueError(f"OBJ exceeds the {MAX_TOTAL_VERTICES}-vertex limit.")
            elif fields[0] == "f":
                if len(fields) < 4:
                    raise ValueError(f"OBJ face line {line_number} must have at least three vertices.")
                face = []
                for item in fields[1:]:
                    raw_index = item.split("/", 1)[0]
                    if not raw_index:
                        raise ValueError(f"OBJ face line {line_number} has a missing vertex index.")
                    value = int(raw_index)
                    index = value - 1 if value > 0 else len(source_vertices) + value
                    if index < 0 or index >= len(source_vertices):
                        raise ValueError(f"OBJ face line {line_number} references an invalid vertex.")
                    face.append(index)
                for index in range(1, len(face) - 1):
                    triangle = (face[0], face[index], face[index + 1])
                    if len(set(triangle)) != 3:
                        raise ValueError(f"OBJ face line {line_number} contains a degenerate triangle.")
                    triangles.append(triangle)
                    if len(triangles) > MAX_TOTAL_TRIANGLES:
                        raise ValueError(f"OBJ exceeds the {MAX_TOTAL_TRIANGLES}-triangle limit.")
    if not triangles:
        raise ValueError("OBJ contains no polygon faces.")
    return source_vertices, triangles


def _safe_member(name: str) -> bool:
    if not name or "\\" in name:
        return False
    path = PurePosixPath(name)
    return not path.is_absolute() and all(part not in {"", ".", ".."} for part in path.parts)


def _parse_3mf(path: Path) -> dict[str, Any]:
    size = path.stat().st_size
    if size <= 0 or size > MAX_ARCHIVE_BYTES:
        raise ValueError(f"3MF is empty or exceeds the {MAX_ARCHIVE_BYTES}-byte archive limit.")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError("3MF is not a valid ZIP package.") from exc
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ValueError("3MF package contains duplicate paths.")
        if len(infos) > 256 or any(not _safe_member(name) for name in names):
            raise ValueError("3MF package has too many parts or an unsafe path.")
        total = 0
        for info in infos:
            if info.flag_bits & 1:
                raise ValueError("Encrypted 3MF package entries are not supported.")
            total += info.file_size
            if total > MAX_ARCHIVE_BYTES:
                raise ValueError("3MF uncompressed contents exceed the 256 MiB limit.")
        required = {"[Content_Types].xml", "_rels/.rels"}
        if not required.issubset(names):
            raise ValueError("3MF package is missing content types or root relationships.")
        content_xml = archive.read("[Content_Types].xml")
        rels_xml = archive.read("_rels/.rels")
        if b"<!DOCTYPE" in content_xml.upper() or b"<!ENTITY" in content_xml.upper() or b"<!DOCTYPE" in rels_xml.upper():
            raise ValueError("DTD declarations are not allowed in a 3MF package.")
        content_root = ET.fromstring(content_xml)
        content_ok = any(element.get("Extension", "").lower() == "model"
                         and element.get("ContentType") == MODEL_CONTENT_TYPE
                         for element in content_root)
        rels_root = ET.fromstring(rels_xml)
        model_targets = [item.get("Target", "") for item in rels_root
                         if item.get("Type") == MODEL_REL]
        if len(model_targets) != 1:
            raise ValueError("3MF package must have one root model relationship.")
        model_target = model_targets[0].lstrip("/")
        if not _safe_member(model_target) or model_target not in names:
            raise ValueError("3MF root relationship references an unsafe or missing model part.")
        if not content_ok:
            overrides = [item.get("PartName", "").lstrip("/") for item in content_root
                         if item.get("ContentType") == MODEL_CONTENT_TYPE]
            if model_target not in overrides:
                raise ValueError("3MF model part has no matching model content type.")
        model_bytes = archive.read(model_target)
        if b"<!DOCTYPE" in model_bytes.upper() or b"<!ENTITY" in model_bytes.upper():
            raise ValueError("DTD declarations are not allowed in a 3MF model part.")
        root = ET.fromstring(model_bytes)
        if root.tag != qname("model"):
            raise ValueError("3MF model does not use the 3MF Core namespace.")
        unit = root.get("unit", "millimeter")
        if unit not in UNIT_TO_MM:
            raise ValueError("3MF model uses an unsupported unit.")
        resources = root.find(qname("resources"))
        build = root.find(qname("build"))
        if resources is None or build is None:
            raise ValueError("3MF model needs resources and a build section.")
        resource_ids: set[int] = set()
        property_groups: dict[int, list[ET.Element]] = {}
        objects: dict[int, dict[str, Any]] = {}
        total_vertices = 0
        total_triangles = 0
        total_components = 0
        pending_properties: list[tuple[int, int]] = []
        for resource in resources:
            raw_id = resource.get("id")
            if raw_id is None:
                continue
            resource_id = int(raw_id)
            if resource_id <= 0 or resource_id in resource_ids:
                raise ValueError("3MF resource IDs must be positive integers and unique.")
            resource_ids.add(resource_id)
            local_name = resource.tag.rsplit("}", 1)[-1]
            if local_name in {"basematerials", "colorgroup"}:
                if local_name == "basematerials":
                    materials = list(resource.findall(qname("base")))
                else:
                    materials = [child for child in resource.iter() if child is not resource and
                                 (child.tag.rsplit("}", 1)[-1] == "color" or
                                  (child.tag.rsplit("}", 1)[-1] == "property" and child.get("group") == "color"))]
                if not materials:
                    raise ValueError("3MF material and color group resources cannot be empty.")
                property_groups[resource_id] = materials
            elif resource.tag == qname("object"):
                object_id = resource_id
                mesh = resource.find(qname("mesh"))
                components_node = resource.find(qname("components"))
                if (mesh is None) == (components_node is None):
                    raise ValueError("A 3MF object must contain exactly one mesh or components element.")
                vertices: list[tuple[float, float, float]] = []
                triangles: list[tuple[int, int, int]] = []
                components: list[tuple[int, tuple[float, ...]]] = []
                if mesh is not None:
                    vertex_node = mesh.find(qname("vertices"))
                    triangle_node = mesh.find(qname("triangles"))
                    if vertex_node is None or triangle_node is None:
                        raise ValueError("3MF mesh must have vertices and triangles.")
                    for vertex in vertex_node.findall(qname("vertex")):
                        vertices.append(tuple(_finite_number(vertex.get(axis, ""), "3MF vertex")
                                               for axis in ("x", "y", "z")))
                    for triangle in triangle_node.findall(qname("triangle")):
                        face = tuple(int(triangle.get(key, "-1")) for key in ("v1", "v2", "v3"))
                        if len(set(face)) != 3 or min(face) < 0 or max(face) >= len(vertices):
                            raise ValueError("3MF triangle references invalid vertex indexes.")
                        triangles.append(face)
                    if not vertices or not triangles:
                        raise ValueError("3MF mesh must contain at least one vertex and triangle.")
                    if resource.get("type", "model") == "model" and len(triangles) < 4:
                        raise ValueError("A 3MF model object must have at least four triangles; use type=surface for an open surface.")
                    total_vertices += len(vertices)
                    total_triangles += len(triangles)
                    if total_vertices > MAX_TOTAL_VERTICES or total_triangles > MAX_TOTAL_TRIANGLES:
                        raise ValueError("3MF geometry exceeds the configured vertex or triangle limit.")
                    object_material = resource.get("pid")
                    object_pindex = resource.get("pindex")
                    if object_material is not None:
                        pending_properties.append((int(object_material), int(object_pindex or "0")))
                    for triangle_node_item in triangle_node.findall(qname("triangle")):
                        pid = triangle_node_item.get("pid", object_material)
                        if pid is not None:
                            group_id = int(pid)
                            for index_text in (triangle_node_item.get(key) for key in ("p1", "p2", "p3")):
                                if index_text is not None:
                                    pending_properties.append((group_id, int(index_text)))
                else:
                    assert components_node is not None
                    for component in components_node.findall(qname("component")):
                        component_id = int(component.get("objectid", "-1"))
                        transform = _parse_transform(component.get("transform"), "3MF component transform")
                        components.append((component_id, transform))
                    total_components += len(components)
                    if total_components > MAX_COMPONENT_INSTANCES:
                        raise ValueError(f"3MF exceeds the {MAX_COMPONENT_INSTANCES}-component limit.")
                if len(objects) >= MAX_OBJECTS:
                    raise ValueError(f"3MF exceeds the {MAX_OBJECTS}-object limit.")
                objects[object_id] = {"id": object_id, "name": resource.get("name", ""),
                                      "type": resource.get("type", "model"), "vertices": vertices,
                                      "triangles": triangles, "components": components,
                                      "pid": resource.get("pid"), "pindex": resource.get("pindex")}
        # Resolve material references after all resource IDs have been parsed.
        for group_id, index in pending_properties:
            if group_id not in resource_ids:
                raise ValueError("3MF mesh references a missing material resource.")
            if group_id in property_groups and (index < 0 or index >= len(property_groups[group_id])):
                raise ValueError("3MF mesh references a missing material resource or invalid material index.")
        if not objects:
            raise ValueError("3MF model has no geometry objects.")
        build_items = []
        for item in build.findall(qname("item")):
            object_id = int(item.get("objectid", "-1"))
            if object_id not in objects:
                raise ValueError("3MF build references a missing object.")
            build_items.append({"objectid": object_id,
                                "transform": _parse_transform(item.get("transform"), "3MF build transform")})
        if not build_items:
            raise ValueError("3MF build contains no geometry items.")
        for record in objects.values():
            for component_id, _ in record["components"]:
                if component_id not in objects:
                    raise ValueError("3MF component references a missing object.")
        visiting: set[int] = set()
        visited: set[int] = set()
        def check_cycle(object_id: int) -> None:
            if object_id in visiting:
                raise ValueError("3MF component references contain a cycle.")
            if object_id in visited:
                return
            visiting.add(object_id)
            for child, _ in objects[object_id]["components"]:
                check_cycle(child)
            visiting.remove(object_id)
            visited.add(object_id)
        for object_id in objects:
            check_cycle(object_id)
        for group_id, materials in property_groups.items():
            for material in materials:
                if material.tag.rsplit("}", 1)[-1] == "base":
                    color = material.get("displaycolor", "")
                    if not material.get("name") or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
                        raise ValueError(f"3MF base material resource {group_id} has invalid name or display color.")
                elif material.tag.rsplit("}", 1)[-1] in {"color", "property"}:
                    color = material.get("color", material.get("value", ""))
                    if not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
                        raise ValueError(f"3MF color group resource {group_id} has an invalid color.")
        bounds_points: list[tuple[float, float, float]] = []
        def collect(object_id: int, matrix: tuple[float, ...], depth: int = 0) -> None:
            if depth > 64:
                raise ValueError("3MF component nesting exceeds the 64-level limit.")
            record = objects[object_id]
            for point in record["vertices"]:
                bounds_points.append(_transform_point(point, matrix))
            for child, transform in record["components"]:
                collect(child, _matmul(transform, matrix), depth + 1)
        for item in build_items:
            collect(item["objectid"], item["transform"])
            if len(bounds_points) > MAX_TOTAL_VERTICES * 4:
                raise ValueError("Expanded 3MF assembly exceeds the geometry inspection limit.")
        scale = UNIT_TO_MM[unit]
        bounds = _mesh_bounds([tuple(axis * scale for axis in point) for point in bounds_points])
        quality = []
        for object_id, record in objects.items():
            if record["triangles"] and len(record["triangles"]) <= 250_000:
                quality.append({"id": object_id, "name": record["name"],
                                **_mesh_quality(record["vertices"], record["triangles"])})
        return {"valid": True, "path": str(path), "sha256": digest.hexdigest(),
                "package_parts": len(infos), "unit": unit, "geometry_objects": len(objects),
                "build_items": len(build_items), "component_instances": sum(len(x["components"]) for x in objects.values()),
                "vertices": total_vertices, "triangles": total_triangles,
                "materials": sum(len(x) for x in property_groups.values()),
                "bounds_mm": bounds, "mesh_quality": quality,
                "objects": [{"id": item["id"], "name": item["name"], "type": item["type"],
                             "vertices": len(item["vertices"]), "triangles": len(item["triangles"]),
                             "component_instances": len(item["components"])} for item in objects.values()],
                "build": build_items}


def _parse_sources(sources: Any) -> list[dict[str, Any]]:
    try:
        manifest_bytes = json.dumps(sources, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("sources must be a JSON array of mesh source objects.") from exc
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise ValueError(f"sources exceeds the {MAX_MANIFEST_BYTES}-byte limit.")
    if not isinstance(sources, list) or not 1 <= len(sources) <= MAX_OBJECTS:
        raise ValueError(f"sources must contain 1-{MAX_OBJECTS} mesh source objects.")
    parsed = []
    for number, source in enumerate(sources, 1):
        if not isinstance(source, dict):
            raise ValueError(f"Mesh source {number} must be a JSON object.")
        path = workspace_path(source.get("path", ""), must_exist=True)
        suffix = path.suffix.lower()
        if not path.is_file() or suffix not in {".stl", ".obj"}:
            raise ValueError(f"Mesh source {number} must be an existing STL or OBJ file in the workspace.")
        scale_to_mm = _finite_number(source.get("scale_to_mm", 1.0), f"Mesh source {number} scale_to_mm")
        if not 1e-9 <= scale_to_mm <= 1e9:
            raise ValueError("scale_to_mm must be greater than zero and no more than 1,000,000,000.")
        transform_value = source.get("transform", list(IDENTITY))
        if not isinstance(transform_value, list) or len(transform_value) != 12:
            raise ValueError(f"Mesh source {number} transform must be an array of 12 3MF row-major values.")
        transform = tuple(_finite_number(x, f"Mesh source {number} transform") for x in transform_value)
        transform = _parse_transform(" ".join(map(str, transform)), f"Mesh source {number} transform")
        color = source.get("color", "#B4C6D0FF")
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
            raise ValueError(f"Mesh source {number} color must be #RRGGBB or #RRGGBBAA.")
        if len(color) == 7:
            color += "FF"
        object_type = source.get("object_type", "model")
        if object_type not in {"model", "solidsupport", "support", "surface", "other"}:
            raise ValueError(f"Mesh source {number} object_type is not a valid 3MF object type.")
        name = source.get("name") or path.stem
        material_name = source.get("material") or name
        if not isinstance(name, str) or not name.strip() or not isinstance(material_name, str) or not material_name.strip():
            raise ValueError(f"Mesh source {number} needs non-empty name and material strings.")
        if len(name) > 200 or len(material_name) > 200:
            raise ValueError(f"Mesh source {number} names must be 200 characters or fewer.")
        if suffix == ".stl":
            vertices, triangles = _load_stl(path, scale_to_mm)
        else:
            vertices, triangles = _load_obj(path, scale_to_mm)
        parsed.append({"path": path, "name": name.strip(), "material": material_name.strip(),
                       "color": color.upper(), "object_type": object_type, "transform": transform,
                       "vertices": vertices, "triangles": triangles})
    if sum(len(source["triangles"]) for source in parsed) > MAX_TOTAL_TRIANGLES:
        raise ValueError(f"Assembly exceeds the {MAX_TOTAL_TRIANGLES}-triangle limit.")
    if sum(len(source["vertices"]) for source in parsed) > MAX_TOTAL_VERTICES:
        raise ValueError(f"Assembly exceeds the {MAX_TOTAL_VERTICES}-vertex limit.")
    estimated_xml_bytes = sum(len(source["vertices"]) * 60 + len(source["triangles"]) * 160 for source in parsed)
    if estimated_xml_bytes > 240 * 1024 * 1024:
        raise ValueError("Estimated 3MF model XML exceeds the 240 MiB safe creation limit.")
    return parsed


def _package_3mf(
    output: Path,
    sources: list[dict[str, Any]],
    *,
    title: str,
    description: str,
    overwrite: bool,
) -> None:
    if output.exists() and not overwrite:
        raise ValueError("Output already exists. Set overwrite=true only after confirming it may be replaced.")
    if any(source["path"] == output for source in sources):
        raise ValueError("Output path must be different from every source mesh path.")
    used_material_names: dict[str, str] = {}
    for source in sources:
        name, color = source["material"], source["color"]
        if name in used_material_names and used_material_names[name] != color:
            source["material"] = f"{name} ({color[1:7]})"
        used_material_names[source["material"]] = color
    colors: dict[tuple[str, str], int] = {}
    for source in sources:
        key = (source["material"], source["color"])
        if key not in colors:
            colors[key] = len(colors)
    ET.register_namespace("", CORE_NS)
    model = ET.Element(qname("model"), {"unit": "millimeter", "{http://www.w3.org/XML/1998/namespace}lang": "en-US"})
    for name, value in (("Title", title or output.stem), ("Description", description),
                        ("Application", "OpenHands Local CAD Tools")):
        if value:
            ET.SubElement(model, qname("metadata"), {"name": name}).text = value[:2048]
    resources = ET.SubElement(model, qname("resources"))
    base_materials = ET.SubElement(resources, qname("basematerials"), {"id": "1"})
    color_ids = {}
    for (material, color), index in colors.items():
        ET.SubElement(base_materials, qname("base"), {"name": material[:200], "displaycolor": color})
        color_ids[(material, color)] = index
    build = ET.SubElement(model, qname("build"))
    for source_index, source in enumerate(sources, 2):
        material_index = color_ids[(source["material"], source["color"])]
        object_node = ET.SubElement(resources, qname("object"), {
            "id": str(source_index), "name": source["name"], "type": source["object_type"],
            "pid": "1", "pindex": str(material_index),
        })
        mesh = ET.SubElement(object_node, qname("mesh"))
        vertex_node = ET.SubElement(mesh, qname("vertices"))
        for x, y, z in source["vertices"]:
            ET.SubElement(vertex_node, qname("vertex"), {"x": format(x, ".9g"), "y": format(y, ".9g"), "z": format(z, ".9g")})
        triangle_node = ET.SubElement(mesh, qname("triangles"))
        for a, b, c in source["triangles"]:
            ET.SubElement(triangle_node, qname("triangle"), {
                "v1": str(a), "v2": str(b), "v3": str(c), "pid": "1",
                "p1": str(material_index), "p2": str(material_index), "p3": str(material_index),
            })
        item_attrs = {"objectid": str(source_index)}
        if source["transform"] != IDENTITY:
            item_attrs["transform"] = " ".join(format(value, ".9g") for value in source["transform"])
        ET.SubElement(build, qname("item"), item_attrs)
    model_data = ET.tostring(model, encoding="utf-8", xml_declaration=True)
    content_types = ET.Element(f"{{{CONTENT_NS}}}Types")
    ET.SubElement(content_types, f"{{{CONTENT_NS}}}Default", {
        "Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
    ET.SubElement(content_types, f"{{{CONTENT_NS}}}Default", {"Extension": "model", "ContentType": MODEL_CONTENT_TYPE})
    rels = ET.Element(f"{{{PACKAGE_NS}}}Relationships")
    ET.SubElement(rels, f"{{{PACKAGE_NS}}}Relationship", {
        "Target": "/3D/3dmodel.model", "Id": "rel-1", "Type": MODEL_REL})
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr("[Content_Types].xml", ET.tostring(content_types, encoding="utf-8", xml_declaration=True))
            archive.writestr("_rels/.rels", ET.tostring(rels, encoding="utf-8", xml_declaration=True))
            archive.writestr("3D/3dmodel.model", model_data)
        _parse_3mf(temporary)
        if overwrite:
            os.replace(temporary, output)
        else:
            os.link(temporary, output)
            temporary.unlink()
        os.chmod(output, 0o664)
    finally:
        temporary.unlink(missing_ok=True)


def _repair_resource_id_collisions(source: Path, output: Path, *, overwrite: bool) -> dict[str, Any]:
    if source == output:
        raise ValueError("Repair output must be a separate file so the original 3MF remains available.")
    if output.exists() and not overwrite:
        raise ValueError("Output already exists. Set overwrite=true only after confirming it may be replaced.")
    with zipfile.ZipFile(source) as original:
        infos = original.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or len(infos) > 256 or any(not _safe_member(name) for name in names):
            raise ValueError("3MF package has duplicate paths, too many parts, or an unsafe path.")
        if sum(info.file_size for info in infos) > MAX_ARCHIVE_BYTES:
            raise ValueError("3MF uncompressed contents exceed the 256 MiB limit.")
        rels = ET.fromstring(original.read("_rels/.rels"))
        targets = [item.get("Target", "") for item in rels if item.get("Type") == MODEL_REL]
        if len(targets) != 1:
            raise ValueError("3MF package must have one root model relationship.")
        model_part = targets[0].lstrip("/")
        if not _safe_member(model_part) or model_part not in names:
            raise ValueError("3MF package root relationship points to a missing or unsafe model part.")
        model_data = original.read(model_part)
        if b"<!DOCTYPE" in model_data.upper() or b"<!ENTITY" in model_data.upper():
            raise ValueError("DTD declarations are not allowed in a 3MF model part.")
        root = ET.fromstring(model_data)
        if root.tag != qname("model"):
            raise ValueError("3MF model does not use the 3MF Core namespace.")
        resources = root.find(qname("resources"))
        if resources is None:
            raise ValueError("3MF model is missing its resources section.")
        objects = [item for item in resources if item.tag == qname("object") and item.get("id")]
        groups = [item for item in resources if item.tag != qname("object") and item.get("id")]
        object_ids = [int(item.get("id", "-1")) for item in objects]
        group_ids = [int(item.get("id", "-1")) for item in groups]
        if len(object_ids) != len(set(object_ids)):
            raise ValueError("Duplicate object IDs are ambiguous and cannot be repaired automatically.")
        if len(group_ids) != len(set(group_ids)):
            raise ValueError("Duplicate material/resource group IDs are ambiguous and cannot be repaired automatically.")
        collisions = set(object_ids) & set(group_ids)
        if not collisions:
            summary = _parse_3mf(source)
            return {"repaired": False, "reason": "No object/material resource ID collisions were found.",
                    "source": str(source), "summary": summary}
        if any(value <= 0 for value in object_ids + group_ids):
            raise ValueError("Resource IDs must be positive integers before collision repair.")
        next_id = max(object_ids + group_ids, default=0) + 1
        id_map: dict[str, int] = {}
        for group in groups:
            old = int(group.get("id", "-1"))
            if old in collisions:
                group.set("id", str(next_id))
                id_map[str(old)] = next_id
                next_id += 1
        for element in root.iter():
            if element.tag not in {qname("object"), qname("triangle")}:
                continue
            pid = element.get("pid")
            if pid is not None and pid in id_map:
                element.set("pid", str(id_map[pid]))
        repaired_model = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
        try:
            with zipfile.ZipFile(temporary, "w") as repaired:
                repaired.comment = original.comment
                for info in infos:
                    data = repaired_model if info.filename == model_part else original.read(info.filename)
                    repaired.writestr(info, data)
            summary = _parse_3mf(temporary)
            if overwrite:
                os.replace(temporary, output)
            else:
                os.link(temporary, output)
                temporary.unlink()
            os.chmod(output, 0o664)
        finally:
            temporary.unlink(missing_ok=True)
    return {"repaired": True, "source": str(source), "output": str(output),
            "resource_id_map": id_map, "summary": _parse_3mf(output)}


@SERVER.tool()
def create_3mf_from_meshes(
    sources: list[dict[str, Any]],
    output_path: str,
    title: str = "",
    description: str = "",
    overwrite: bool = False,
) -> str:
    """Package workspace STL/OBJ parts into a millimeter 3MF. Pass sources as an array of objects with path, name, material, color, optional scale_to_mm, 12-value transform, and optional object_type."""
    if len(title) > 2048 or len(description) > 2048:
        raise ValueError("title and description must be 2048 characters or fewer.")
    parsed_sources = _parse_sources(sources)
    output = workspace_output_path(output_path, suffix=".3mf")
    _package_3mf(output, parsed_sources, title=title, description=description, overwrite=overwrite)
    result = _parse_3mf(output)
    return json.dumps({"created": str(output), "source_meshes": len(parsed_sources), **result}, ensure_ascii=False, indent=2)


@SERVER.tool()
def inspect_3mf(path: str) -> str:
    """Inspect a workspace 3MF package: object/build structure, units, materials, dimensions, and mesh topology."""
    target = workspace_path(path, must_exist=True)
    if not target.is_file() or target.suffix.lower() != ".3mf":
        raise ValueError("path must be an existing .3mf file in the workspace.")
    return json.dumps(_parse_3mf(target), ensure_ascii=False, indent=2)


@SERVER.tool()
def repair_3mf_resource_ids(path: str, output_path: str = "", overwrite: bool = False) -> str:
    """Repair unambiguous object/material resource ID collisions in a 3MF while preserving other package parts and the original file."""
    source = workspace_path(path, must_exist=True)
    if not source.is_file() or source.suffix.lower() != ".3mf":
        raise ValueError("path must be an existing .3mf file in the workspace.")
    output = workspace_output_path(output_path or str(source.with_name(f"{source.stem}_repaired.3mf")), suffix=".3mf")
    return json.dumps(_repair_resource_id_collisions(source, output, overwrite=overwrite),
                      ensure_ascii=False, indent=2)


@SERVER.tool()
def validate_3mf(path: str) -> str:
    """Validate 3MF ZIP parts, relationships, XML, units, geometry indexes, build references, materials, transforms, and component cycles."""
    try:
        target = workspace_path(path, must_exist=True)
        if not target.is_file() or target.suffix.lower() != ".3mf":
            raise ValueError("path must be an existing .3mf file in the workspace.")
        result = _parse_3mf(target)
        result["printability_notes"] = [
            "Structural validity does not prove that a slicer profile, printer-specific material mapping, wall thickness, or print orientation is suitable.",
            "Check each mesh's closed_oriented_shell value before relying on it as a solid printable part.",
        ]
        return json.dumps(result, ensure_ascii=False, indent=2)
    except (ValueError, OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
        return json.dumps({"valid": False, "error": str(exc)}, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    SERVER.run(transport="stdio")
