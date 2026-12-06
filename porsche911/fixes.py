"""Fixes: greenhouse shape, glass, wheel arch depth, interior visibility, headlight placement."""
import bpy, bmesh, math
from mathutils import Vector

def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj

def new_mesh_obj(name, mesh):
    return link(bpy.data.objects.new(name, mesh))

def smooth(obj, angle=math.radians(45)):
    for p in obj.data.polygons:
        p.use_smooth = True

def get_mat(name):
    return bpy.data.materials.get(name)

M_paint = get_mat("paint_red")
M_glass = get_mat("glass_dark")
M_darktrim = get_mat("trim_dark")
M_chrome = get_mat("chrome")
M_taillight = get_mat("taillight_red")

# --- delete old glass quads and rebuild as solidified curved bands ---
for o in list(bpy.data.objects):
    if o.name.startswith(("windshield_", "rearglass_", "sideglass_")):
        bpy.data.objects.remove(o, do_unlink=True)

def glass_band(name, xs, w_start, w_end, thick=0.8):
    """Curved glass band from a list of (x, z) points across the car."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    n = len(xs)
    rows = []
    for i, (x, z) in enumerate(xs):
        t = i / (n - 1)
        w = w_start + (w_end - w_start) * t
        # arc across: center point higher than edges
        pts = []
        steps = 6
        for j in range(steps + 1):
            u = j / steps * 2 - 1  # -1..1
            y = u * w
            zz = z - (1 - abs(u)) * 0  # flat band
            pts.append(bm.verts.new((x, y, zz)))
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
    o = new_mesh_obj(name, mesh)
    sol = o.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = thick
    o.data.materials.append(M_glass)
    smooth(o)
    return o

# windshield: steep rake like reference (x 56->74, z 26->41)
glass_band("windshield", [(56, 26.0), (60, 30.5), (64, 34.5), (68, 38.0), (72, 40.5), (75, 42.0)],
           24, 20)
# rear glass: fastback slope (x 110->136, z 42->30)
glass_band("rearglass", [(110, 42.5), (115, 41.0), (120, 39.0), (125, 36.5), (130, 33.5), (135, 31.0)],
           21, 17)
# side windows: slightly tilted quads with solidify
for ys, tag in ((-1, "L"), (1, "R")):
    mesh = bpy.data.meshes.new("sideglass_" + tag)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((64, ys * 20.5, 31.5), (64, ys * 20.5, 25.0),
                                    (102, ys * 20.5, 25.0), (102, ys * 20.5, 35.0))]
    bm.faces.new(vs if ys > 0 else vs[::-1])
    bm.to_mesh(mesh)
    bm.free()
    o = new_mesh_obj("sideglass_" + tag, mesh)
    sol = o.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = 0.8
    o.data.materials.append(M_glass)
    smooth(o)

# --- deepen wheel arches: boolean cut with taller cylinders ---
# --- deepen wheel arches: boolean cut with larger cylinders ---
body = bpy.data.objects.get("body")
if body:
    for name, x in (("front", 30.0), ("rear", 118.0)):
        for side, ys in (("L", -1), ("R", 1)):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=18.0, depth=14,
                                                location=(x, ys * 24.0, AXLE_Z if False else 15.5),
                                                rotation=(math.pi / 2, 0, 0))
            c = bpy.context.active_object
            c.name = "archcut2_%s_%s" % (name, side)
            mod = body.modifiers.new("arch", "BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.object = c
            bpy.context.view_layer.objects.active = body
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(c, do_unlink=True)

# --- headlights: proper round units recessed into front fenders ---
for o in list(bpy.data.objects):
    if o.name.startswith(("headlight_", "headlight_inner_")):
        bpy.data.objects.remove(o, do_unlink=True)
for ys, tag in ((-1, "L"), (1, "R")):
    y = ys * 16.0
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=5.0,
                                         location=(7.0, y, 23.0))
    h = bpy.context.active_object
    h.name = "headlight_" + tag
    h.scale = (0.5, 1, 1)
    h.data.materials.append(get_mat("headlight_lens"))
    smooth(h)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10, radius=4.2,
                                         location=(6.6, y, 23.0))
    r = bpy.context.active_object
    r.name = "headlight_inner_" + tag
    r.scale = (0.4, 1, 1)
    r.data.materials.append(get_mat("headlight_inner"))
    smooth(r)

# --- glass material: darker, more reflective ---
if M_glass:
    bsdf = M_glass.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.02, 0.025, 0.035, 1)
        bsdf.inputs["Roughness"].default_value = 0.03
        bsdf.inputs["Metallic"].default_value = 0.4
        bsdf.inputs["Alpha"].default_value = 0.55

# --- paint: brighter red like reference ---
if M_paint:
    bsdf = M_paint.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.62, 0.015, 0.02, 1)
        bsdf.inputs["Metallic"].default_value = 0.25
        bsdf.inputs["Roughness"].default_value = 0.12

# --- interior: raise seats so they show through glass ---
for tag in ("L", "R"):
    for prefix, dz in (("seat_base_", 4), ("seat_back_", 6), ("headrest_", 6)):
        o = bpy.data.objects.get(prefix + tag)
        if o:
            o.location.z += dz

out = bpy.data.filepath or "/home/michael/AI/LocalLLM/porsche911/porsche_911.blend"
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SAVED", out)