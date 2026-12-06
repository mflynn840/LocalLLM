"""Rebuild the Porsche 911 model to match reference photos (headless)."""
import bpy, bmesh, math
from mathutils import Vector

L = 150.0
W = 56.0
WB_F = 30.0
WB_R = 118.0
WHEEL_R = 15.5
WHEEL_W = 9.0
AXLE_Z = WHEEL_R

def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj

def new_mesh_obj(name, mesh):
    return link(bpy.data.objects.new(name, mesh))

def smooth(obj, angle=math.radians(45)):
    for p in obj.data.polygons:
        p.use_smooth = True
    try:
        obj.data.use_auto_smooth = True
        obj.data.auto_smooth_angle = angle
    except AttributeError:
        pass

def mat_principled(name, color, metallic=0.0, rough=0.5, alpha=1.0,
                   emission=None, emission_str=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(out.inputs["Surface"], bsdf.outputs["BSDF"])
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = emission_str
    return m

M_paint = mat_principled("paint_red", (0.55, 0.02, 0.02), metallic=0.35, rough=0.18)
M_glass = mat_principled("glass_dark", (0.05, 0.06, 0.08), rough=0.05, alpha=0.35)
M_tire = mat_principled("tire_black", (0.015, 0.015, 0.015), rough=0.9)
M_rim = mat_principled("rim_black", (0.03, 0.03, 0.03), metallic=0.6, rough=0.35)
M_chrome = mat_principled("chrome", (0.9, 0.9, 0.92), metallic=1.0, rough=0.08)
M_darktrim = mat_principled("trim_dark", (0.02, 0.02, 0.02), rough=0.6)
M_leather = mat_principled("leather_black", (0.04, 0.04, 0.045), rough=0.8)
M_headlamp = mat_principled("headlight_lens", (0.9, 0.9, 0.95), rough=0.02, alpha=0.5)
M_reflector = mat_principled("headlight_inner", (0.85, 0.87, 0.9), metallic=0.9,
                             rough=0.15, emission=(0.9, 0.92, 1.0), emission_str=4.0)
M_taillight = mat_principled("taillight_red", (0.5, 0.0, 0.0), rough=0.3,
                             emission=(1.0, 0.02, 0.02), emission_str=2.5)
M_plate = mat_principled("plate_white", (0.9, 0.9, 0.88), rough=0.4)
M_ground = mat_principled("ground_gray", (0.35, 0.35, 0.36), rough=0.9)

PROFILE = [
    (0.0,  10.0, 20.0, 19.0),
    (2.0,   6.5, 24.5, 21.0),
    (6.0,   4.5, 26.8, 22.5),
    (12.0,  4.0, 27.6, 23.5),
    (20.0,  4.0, 28.0, 24.0),
    (30.0,  4.0, 28.0, 24.5),
    (40.0,  4.5, 27.6, 25.5),
    (50.0,  5.0, 27.2, 27.5),
    (58.0,  5.0, 27.0, 29.5),
    (70.0,  5.0, 26.8, 31.5),
    (82.0,  5.0, 26.8, 33.0),
    (95.0,  5.0, 27.4, 34.0),
    (108.0, 5.0, 28.0, 34.5),
    (120.0, 5.5, 28.0, 34.0),
    (130.0, 6.5, 27.2, 33.0),
    (138.0, 8.0, 26.0, 31.5),
    (144.0, 9.5, 24.0, 30.0),
    (148.0, 11.0, 21.0, 28.5),
    (150.0, 12.5, 18.0, 27.0),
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
    if x < 58:
        return None
    if x <= 92:
        t = (x - 58) / (92 - 58)
        return 31.5 + (43.5 - 31.5) * math.sin(t * math.pi / 2)
    if x >= 140:
        return None
    t = (x - 92) / (140 - 92)
    return 43.5 - (43.5 - 29.0) * (t ** 1.35)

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
        y = hw * math.sin(t * math.pi / 2) ** 0.35
        pts.append((y, z))
    if rz is not None:
        gw = hw * 0.72
        pts.append((gw, shoulder + (rz - shoulder) * 0.35))
        pts.append((gw * 0.95, rz - 1.0))
        pts.append((gw * 0.85, rz))
        pts.append((-gw * 0.85, rz))
        pts.append((-gw * 0.95, rz - 1.0))
        pts.append((-gw, shoulder + (rz - shoulder) * 0.35))
    else:
        pts.append((shoulder * 0.9, shoulder + 0.5))
        pts.append((-shoulder * 0.9, shoulder + 0.5))
    for i in range(n_side - 1, -1, -1):
        t = i / (n_side - 1)
        z = bottom + (shoulder - bottom) * t
        y = hw * math.sin(t * math.pi / 2) ** 0.35
        pts.append((-y, z))
    return pts

def make_body():
    mesh = bpy.data.meshes.new("body_mesh")
    bm = bmesh.new()
    xs = [p[0] for p in PROFILE]
    dense = []
    for a, b in zip(xs, xs[1:]):
        steps = max(1, int(round((b - a) / 4)))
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
    obj = new_mesh_obj("body", mesh)
    obj.data.materials.append(M_paint)
    smooth(obj)
    return obj

def make_arch_cutters():
    cutters = []
    for name, x in (("front", WB_F), ("rear", WB_R)):
        for side, ys in (("L", -1), ("R", 1)):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=WHEEL_R + 2.0,
                                                depth=W / 2 + 4,
                                                location=(x, ys * (W / 4 + 2), AXLE_Z),
                                                rotation=(math.pi / 2, 0, 0))
            c = bpy.context.active_object
            c.name = "archcut_" + name + "_" + side
            cutters.append(c)
    return cutters

def apply_arch_cuts(body):
    bpy.context.view_layer.objects.active = body
    for c in make_arch_cutters():
        mod = body.modifiers.new("arch", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.object = c
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(c, do_unlink=True)

def make_wheel(name, x, ys):
    y = ys * (W / 2 - WHEEL_W / 2 - 1.0)
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=WHEEL_R, depth=WHEEL_W,
                                        location=(x, y, AXLE_Z),
                                        rotation=(math.pi / 2, 0, 0))
    tire = bpy.context.active_object
    tire.name = "tire_" + name
    bev = tire.modifiers.new("bev", "BEVEL")
    bev.width = 2.2
    bev.segments = 4
    bpy.context.view_layer.objects.active = tire
    bpy.ops.object.modifier_apply(modifier=bev.name)
    tire.data.materials.append(M_tire)
    smooth(tire, math.radians(40))
    rim_r = WHEEL_R * 0.68
    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=rim_r, depth=WHEEL_W + 0.6,
                                        location=(x, y, AXLE_Z),
                                        rotation=(math.pi / 2, 0, 0))
    rim = bpy.context.active_object
    rim.name = "rim_" + name
    rim.data.materials.append(M_rim)
    smooth(rim, math.radians(40))
    out_y = y + ys * (WHEEL_W / 2 + 0.35)
    for i in range(5):
        ang = i * (2 * math.pi / 5)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(
            x + math.cos(ang) * rim_r * 0.5, out_y, AXLE_Z + math.sin(ang) * rim_r * 0.5))
        s = bpy.context.active_object
        s.name = "spoke_%s_%d" % (name, i)
        s.scale = (rim_r * 0.95, 0.6, 2.2)
        s.rotation_euler = (0, -ang, 0)
        s.data.materials.append(M_rim)
        bev = s.modifiers.new("bev", "BEVEL")
        bev.width = 0.3
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier=bev.name)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=1.6, depth=0.8,
                                        location=(x, out_y + ys * 0.4, AXLE_Z),
                                        rotation=(math.pi / 2, 0, 0))
    cap = bpy.context.active_object
    cap.name = "cap_" + name
    cap.data.materials.append(M_chrome)
    smooth(cap)

def make_quad(name, p1, p2, p3, p4, mat):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in (p1, p2, p3, p4)]
    bm.faces.new(vs)
    bm.to_mesh(mesh)
    bm.free()
    o = new_mesh_obj(name, mesh)
    o.data.materials.append(mat)
    return o

def make_windshield():
    xs = [(56, 26.5), (62, 32.0), (67, 37.5), (72, 41.0)]
    for i in range(len(xs) - 1):
        x0, z0 = xs[i]
        x1, z1 = xs[i + 1]
        w0 = 24 - i * 1.5
        w1 = 24 - (i + 1) * 1.5
        make_quad("windshield_%d" % i,
                  (x0, -w0, z0), (x0, w0, z0), (x1, w1, z1), (x1, -w1, z1), M_glass)

def make_rear_glass():
    xs = [(112, 42.5), (120, 39.5), (128, 35.0), (134, 31.5)]
    for i in range(len(xs) - 1):
        x0, z0 = xs[i]
        x1, z1 = xs[i + 1]
        w0 = 21 - i * 1.0
        w1 = 21 - (i + 1) * 1.0
        make_quad("rearglass_%d" % i,
                  (x0, -w0, z0), (x0, w0, z0), (x1, w1, z1), (x1, -w1, z1), M_glass)

def make_side_windows():
    for ys, tag in ((-1, "L"), (1, "R")):
        y = ys * 20.5
        make_quad("sideglass_" + tag,
                  (64, y, 30.5), (64, y, 24.5), (100, y, 24.5), (100, y, 33.5), M_glass)

def make_interior():
    for ys, tag in ((-1, "L"), (1, "R")):
        y = ys * 11.0
        bpy.ops.mesh.primitive_cube_add(size=1, location=(72, y, 18))
        base = bpy.context.active_object
        base.name = "seat_base_" + tag
        base.scale = (14, 13, 3.5)
        bev = base.modifiers.new("b", "BEVEL")
        bev.width = 1.2
        bev.segments = 3
        bpy.ops.object.modifier_apply(modifier=bev.name)
        base.data.materials.append(M_leather)
        smooth(base)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(80, y, 26))
        back = bpy.context.active_object
        back.name = "seat_back_" + tag
        back.scale = (3.5, 13, 14)
        back.rotation_euler = (0, math.radians(-12), 0)
        bev = back.modifiers.new("b", "BEVEL")
        bev.width = 1.2
        bev.segments = 3
        bpy.ops.object.modifier_apply(modifier=bev.name)
        back.data.materials.append(M_leather)
        smooth(back)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(81.5, y, 34.5))
        hr = bpy.context.active_object
        hr.name = "headrest_" + tag
        hr.scale = (3, 8, 4)
        bev = hr.modifiers.new("b", "BEVEL")
        bev.width = 1.0
        bev.segments = 3
        bpy.ops.object.modifier_apply(modifier=bev.name)
        hr.data.materials.append(M_leather)
        smooth(hr)
    y = -10.0
    bpy.ops.mesh.primitive_torus_add(major_radius=6.5, minor_radius=0.9,
                                     location=(63, y, 27.5),
                                     rotation=(0, math.radians(75), 0))
    sw = bpy.context.active_object
    sw.name = "steering_wheel"
    sw.data.materials.append(M_leather)
    smooth(sw)
    for i in range(3):
        ang = i * (2 * math.pi / 3)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(
            63 + math.cos(ang) * 1.5, y, 27.5 + math.sin(ang) * 1.5))
        s = bpy.context.active_object
        s.name = "sw_spoke_%d" % i
        s.scale = (6.0, 0.8, 1.0)
        s.rotation_euler = (0, math.radians(75) - ang, 0)
        s.data.materials.append(M_leather)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(58, 0, 25.5))
    dash = bpy.context.active_object
    dash.name = "dashboard"
    dash.scale = (7, 50, 4)
    bev = dash.modifiers.new("b", "BEVEL")
    bev.width = 1.0
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier=bev.name)
    dash.data.materials.append(M_darktrim)
    smooth(dash)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(75, 0, 15.5))
    fl = bpy.context.active_object
    fl.name = "int_floor"
    fl.scale = (45, 42, 1.2)
    fl.data.materials.append(M_darktrim)

def make_details():
    for ys, tag in ((-1, "L"), (1, "R")):
        y = ys * 15.5
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=5.2,
                                             location=(5.5, y, 21.5))
        h = bpy.context.active_object
        h.name = "headlight_" + tag
        h.scale = (0.55, 1, 1)
        h.data.materials.append(M_headlamp)
        smooth(h)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10, radius=4.4,
                                             location=(5.2, y, 21.5))
        r = bpy.context.active_object
        r.name = "headlight_inner_" + tag
        r.scale = (0.45, 1, 1)
        r.data.materials.append(M_reflector)
        smooth(r)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(1.2, 0, 10.5))
    intake = bpy.context.active_object
    intake.name = "front_intake"
    intake.scale = (2.2, 34, 6.5)
    bev = intake.modifiers.new("b", "BEVEL")
    bev.width = 0.8
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier=bev.name)
    intake.data.materials.append(M_darktrim)
    for ys, tag in ((-1, "L"), (1, "R")):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(104, ys * 27.5, 24))
        si = bpy.context.active_object
        si.name = "side_intake_" + tag
        si.scale = (9, 1.6, 5)
        bev = si.modifiers.new("b", "BEVEL")
        bev.width = 0.6
        bev.segments = 2
        bpy.ops.object.modifier_apply(modifier=bev.name)
        si.data.materials.append(M_darktrim)
    for ys, tag in ((-1, "L"), (1, "R")):
        y = ys * 26.5
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=2.6,
                                             location=(58, y, 30.5))
        m = bpy.context.active_object
        m.name = "mirror_" + tag
        m.scale = (1.4, 0.8, 0.7)
        m.data.materials.append(M_paint)
        smooth(m)
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.5, depth=3,
                                            location=(58, ys * 24.5, 29.8),
                                            rotation=(math.pi / 2.3, 0, 0))
        st = bpy.context.active_object
        st.name = "mirror_stalk_" + tag
        st.data.materials.append(M_darktrim)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(149.2, 0, 28.5))
    tb = bpy.context.active_object
    tb.name = "taillight_bar"
    tb.scale = (1.4, 50, 2.6)
    bev = tb.modifiers.new("b", "BEVEL")
    bev.width = 0.5
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier=bev.name)
    tb.data.materials.append(M_taillight)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(149.6, 0, 25.5))
    ps = bpy.context.active_object
    ps.name = "rear_letter_strip"
    ps.scale = (0.8, 40, 1.2)
    ps.data.materials.append(M_darktrim)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(150.3, 0, 18))
    pl = bpy.context.active_object
    pl.name = "plate"
    pl.scale = (0.6, 16, 5.5)
    pl.data.materials.append(M_plate)
    for ys in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=2.0, depth=3,
                                            location=(150.0, ys * 8, 8.5),
                                            rotation=(0, math.pi / 2, 0))
        ex = bpy.context.active_object
        ex.name = "exhaust_%d" % ys
        ex.data.materials.append(M_chrome)
        smooth(ex)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(137, 0, 32.2))
    sp = bpy.context.active_object
    sp.name = "spoiler_lip"
    sp.scale = (3.5, 46, 1.2)
    bev = sp.modifiers.new("b", "BEVEL")
    bev.width = 0.5
    bev.segments = 2
    bpy.ops.object.modifier_apply(modifier=bev.name)
    sp.data.materials.append(M_paint)
    smooth(sp)
    for i in range(6):
        y = -10.8 + i * 4.3
        bpy.ops.mesh.primitive_cube_add(size=1, location=(126, y, 34.8))
        hd = bpy.context.active_object
        hd.name = "deckvent_%d" % i
        hd.scale = (6.5, 1.0, 0.8)
        hd.data.materials.append(M_darktrim)

def cleanup_old():
    keep_prefixes = ("camera", "Camera", "cam_", "TmpCam")
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and not obj.name.startswith(keep_prefixes):
            bpy.data.objects.remove(obj, do_unlink=True)
    if bpy.data.objects.get("ground") is None:
        bpy.ops.mesh.primitive_plane_add(size=2000, location=(75, 0, 0))
        g = bpy.context.active_object
        g.name = "ground"
        g.data.materials.append(M_ground)

def setup_lights_world():
    scene = bpy.context.scene
    for lname in ("Area", "Area.001"):
        o = bpy.data.objects.get(lname)
        if o:
            o.data.energy = 300000
            o.location = (75, -150 if lname.endswith("001") else 150, 150)
    if "Sun" in bpy.data.objects:
        s = bpy.data.objects["Sun"]
        s.data.energy = 3.0
        s.rotation_euler = (math.radians(50), math.radians(-10), math.radians(30))
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.75, 0.78, 0.82, 1)
        bg.inputs[1].default_value = 0.8

def main():
    cleanup_old()
    body = make_body()
    apply_arch_cuts(body)
    make_wheel("FL", WB_F, -1)
    make_wheel("FR", WB_F, 1)
    make_wheel("RL", WB_R, -1)
    make_wheel("RR", WB_R, 1)
    make_windshield()
    make_rear_glass()
    make_side_windows()
    make_interior()
    make_details()
    setup_lights_world()
    out = bpy.data.filepath or "/home/michael/AI/LocalLLM/porsche911/porsche_911.blend"
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("SAVED", out)
    print("objects:", len(bpy.data.objects))

main()