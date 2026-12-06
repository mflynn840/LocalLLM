"""Proportion fixes: taller narrower roofline, proper side glass, attached details."""
import bpy, bmesh, math
from mathutils import Vector

def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj

def smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True

def get_mat(name):
    return bpy.data.materials.get(name)

M_paint = get_mat("paint_red")
M_glass = get_mat("glass_dark")
M_darktrim = get_mat("trim_dark")
M_chrome = get_mat("chrome")
M_taillight = get_mat("taillight_red")

WB_F = 30.0
WB_R = 118.0
WHEEL_R = 15.5
WHEEL_W = 9.0
W = 56.0
AXLE_Z = WHEEL_R

# ---------- body: rebuild loft with proper greenhouse ----------
body = bpy.data.objects.get("body")
if body:
    bpy.data.objects.remove(body, do_unlink=True)

PROFILE = [
    (0.0,  10.0, 19.0, 18.0),
    (2.0,   6.5, 23.5, 20.5),
    (6.0,   4.5, 25.8, 22.0),
    (12.0,  4.0, 26.8, 23.0),
    (20.0,  4.0, 27.2, 23.5),
    (30.0,  4.0, 27.2, 24.0),
    (40.0,  4.5, 26.8, 25.0),
    (50.0,  5.0, 26.4, 27.0),
    (58.0,  5.0, 26.2, 29.0),
    (70.0,  5.0, 26.0, 31.0),
    (82.0,  5.0, 26.0, 32.5),
    (95.0,  5.0, 26.6, 33.5),
    (108.0, 5.0, 27.2, 34.0),
    (120.0, 5.5, 27.2, 33.5),
    (130.0, 6.5, 26.4, 32.5),
    (138.0, 8.0, 25.5, 31.0),
    (144.0, 9.5, 23.5, 29.5),
    (148.0, 11.0, 20.5, 28.0),
    (150.0, 12.5, 17.5, 26.5),
]

def interp_profile(x, i):
    if x <= PROFILE[0][0]:
        return PROFILE[0][i]
    if x >= PROFILE[-1][0]:
        return PROFILE[-1][i]
    for a, b in zip(PROFILE, PROFILE[1:]):
        if a[0] <= x <= b[0]:
            t = (x - a[0]) / (b[0] - a[0]) if b[0] != a[0] else 0.0
            return a[i] + (b[i] - a[i]) * t
    return PROFILE[-1][i]

def roof_z(x):
    if x < 56:
        return None
    if x <= 90:
        t = (x - 56) / (90 - 56)
        return 30.0 + (46.0 - 30.0) * math.sin(t * math.pi / 2)
    if x >= 142:
        return None
    t = (x - 90) / (142 - 90)
    return 46.0 - (46.0 - 29.5) * (t ** 1.3)

def section_points(x):
    bottom = interp_profile(x, 1)
    hw = interp_profile(x, 2)
    shoulder = interp_profile(x, 3)
    rz = roof_z(x)
    pts = []
    n_side = 9
    for i in range(n_side):
        t = i / (n_side - 1)
        z = bottom + (shoulder - bottom) * t
        t = i / (n_side - 1)
        z = bottom + (shoulder - bottom) * t
        y = hw * math.sin(t * math.pi / 2) ** 0.35
        pts.append((y, z))
    if rz is not None:
        gw = hw * 0.66
        pts.append((gw, shoulder + (rz - shoulder) * 0.4))
        pts.append((gw * 0.92, rz - 1.2))
        pts.append((gw * 0.8, rz))
        pts.append((-gw * 0.8, rz))
        pts.append((-gw * 0.92, rz - 1.2))
        pts.append((-gw, shoulder + (rz - shoulder) * 0.4))
    else:
        pts.append((shoulder * 0.85, shoulder + 0.6))
        pts.append((-shoulder * 0.85, shoulder + 0.6))
    for i in range(n_side - 1, -1, -1):
        t = i / (n_side - 1)
        z = bottom + (shoulder - bottom) * t
        y = hw * math.sin(t * math.pi / 2) ** 0.35
        pts.append((-y, z))
    return pts

mesh = bpy.data.meshes.new("body_mesh")
bm = bmesh.new()
xs = [p[0] for p in PROFILE]
dense = []
for a, b in zip(xs, xs[1:]):
    steps = max(1, int(round((b - a) / 3.5)))
    for i in range(steps):
        dense.append(a + (b - a) * i / steps)
dense.append(xs[-1])
rings = []
for x in dense:
    ring = [bm.verts.new((x, y, z)) for (y, z) in section_points(x)]
    rings.append(ring)
for r0, r1 in zip(rings, rings[1:]):
    n = min(len(r0), len(r1))
    for i in range(n - 1):
        try:
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
        except ValueError:
            pass
for ring, flip in ((rings[0], True), (rings[-1], False)):
    try:
        bm.faces.new(ring[::-1] if flip else ring)
    except ValueError:
        pass
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(mesh)
bm.free()
body = link(bpy.data.objects.new("body", mesh))
body.data.materials.append(M_paint)
smooth(body)

# ---------- deeper wheel arches ----------
bpy.context.view_layer.objects.active = body
for name, x in (("front", WB_F), ("rear", WB_R)):
    for side, ys in (("L", -1), ("R", 1)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=18.0, depth=15,
                                            location=(x, ys * 23.5, AXLE_Z),
                                            rotation=(math.pi / 2, 0, 0))
        c = bpy.context.active_object
        mod = body.modifiers.new("arch", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.object = c
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(c, do_unlink=True)

# ---------- glass: bigger side windows, proper bands ----------
for o in list(bpy.data.objects):
    if o.name.startswith(("windshield_", "rearglass_", "sideglass_")):
        bpy.data.objects.remove(o, do_unlink=True)

def glass_band(name, xs, w_start, w_end, thick=0.8):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows = []
    n = len(xs)
    for i, (x, z) in enumerate(xs):
        t = i / (n - 1)
        w = w_start + (w_end - w_start) * t
        pts = []
        steps = 6
        for j in range(steps + 1):
            u = j / steps * 2 - 1
            pts.append(bm.verts.new((x, u * w, z)))
        rows.append(pts)
    for r0, r1 in zip(rows, rows[1:]):
        for i in range(len(r0) - 1):
            try:
                bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    o = link(bpy.data.objects.new(name, mesh))
    sol = o.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = thick
    o.data.materials.append(M_glass)
    smooth(o)
    return o

glass_band("windshield", [(55, 26.0), (59, 30.5), (63, 34.5), (67, 38.0), (71, 41.0), (75, 43.5)],
           23, 19)
glass_band("rearglass", [(108, 43.0), (113, 41.5), (118, 39.5), (123, 37.0), (128, 34.0), (133, 31.0)],
           20, 16)
for ys, tag in ((-1, "L"), (1, "R")):
    mesh = bpy.data.meshes.new("sideglass_" + tag)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((62, ys * 18.0, 32.0), (62, ys * 18.0, 25.0),
                                    (104, ys * 18.0, 25.0), (104, ys * 18.0, 36.5))]
    bm.faces.new(vs if ys > 0 else vs[::-1])
    bm.to_mesh(mesh)
    bm.free()
    o = link(bpy.data.objects.new("sideglass_" + tag, mesh))
    sol = o.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = 0.8
    o.data.materials.append(M_glass)
    smooth(o)

# ---------- taillight bar: hug the body ----------
for n in ("taillight_bar",):
    o = bpy.data.objects.get(n)
    if o:
        o.location = (149.4, 0, 27.0)
        o.scale = (1.2, 44, 2.2)
for n in ("rear_letter_strip",):
    o = bpy.data.objects.get(n)
    if o:
        o.location = (149.8, 0, 24.0)
        o.scale = (0.7, 36, 1.0)
for o in list(bpy.data.objects):
    if o.name.startswith("exhaust_"):
        o.location = (149.2, abs(o.location.y) * 0.55 * (1 if o.location.y >= 0 else -1), 9.5)
        o.scale = (2.2, 2.0, 2.0)

# ---------- headlights: sit on front fender slope ----------
for tag, ys in (("L", -1), ("R", 1)):
    h = bpy.data.objects.get("headlight_" + tag)
    if h:
        h.location = (8.5, ys * 15.0, 23.5)
    r = bpy.data.objects.get("headlight_inner_" + tag)
    if r:
        r.location = (8.0, ys * 15.0, 23.5)

# ---------- interior: raise so visible through glass ----------
for tag in ("L", "R"):
    for prefix, dz in (("seat_base_", 5), ("seat_back_", 7), ("headrest_", 8)):
        o = bpy.data.objects.get(prefix + tag)
        if o:
            o.location.z += dz

out = bpy.data.filepath or "/home/michael/AI/LocalLLM/porsche911/porsche_911.blend"
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SAVED", out)