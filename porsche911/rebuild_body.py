import bpy, bmesh, math

def smooth_loft(name, sections, nseg=16):
    bm = bmesh.new()
    rings = []
    for x, w, zb, zt in sections:
        yc = w / 2.0
        h = zt - zb
        ring = []
        for i in range(nseg):
            a = 2 * math.pi * i / nseg
            cy, cz = math.cos(a), math.sin(a)
            py = yc * math.copysign(abs(cy) ** 0.7, cy)
            pz = zb + h/2 + (h/2) * math.copysign(abs(cz) ** 0.7, cz)
            ring.append(bm.verts.new((x, py, pz)))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(nseg):
            bm.faces.new((r0[i], r1[i], r1[(i+1)%nseg], r0[(i+1)%nseg]))
    bm.faces.new(reversed(rings[0]))
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    sub = ob.modifiers.new("subsurf", 'SUBSURF')
    sub.levels = 2
    sub.render_levels = 2
    return ob

def glass_mat():
    m = bpy.data.materials.get("glass_dark")
    if not m:
        m = bpy.data.materials.new("glass_dark")
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Base Color"].default_value = (0.25, 0.28, 0.32, 1)
            b.inputs["Roughness"].default_value = 0.05
            b.inputs["Metallic"].default_value = 0.3
    return m

# Main body loft: 991 convertible proportions
body_secs = [
    (0.5, 24, 13, 23.5),
    (4, 34, 9, 25.5),
    (12, 44, 8, 28),
    (26, 48, 8, 30),
    (42, 47, 8, 30.5),
    (58, 49, 8, 32.5),
   
    sol = ob (75,.modifiers.new("solid", 50, 8,  'SOLIDIFY')34),
    (95, 51
   , 8 sol.thickness =,  35),
    (10.8
    return ob

glass1_lo2ft("wind,shield 5_glass2",, 9 [, 36
   ), (41, 4
   2 (128, 29.8, 50, 10, 37.5, 30.6),
    (46),
    (142, 43, 36.8, 3, 44, 711.6),
]), 37),
    (
glass14_lo9ft(", 38, re12arglass_wrap", [, 34.5
    (86, ),
    (45, 33151.5, 30,.3, 34. 14, 311),
    (9),
]
0, 44,
old = 36.8, bpy 37.6),.data.objects
])

# Clean.get old(" glass objectsbody")
if old:
for n in ("windshield", "
    bpy.data.objects.remove(old, do_unlink=Truewindshield.001)", "windshield_low",

          "rearglass
body = smooth", "rearglass._loft("body001", "ws", body_secs)
paint_frame"):
    o = = bpy.data.material bpy.data.objects.get(n)s.get
    if o:("paint
        bpy.data.objects.remove(o_red")
if, do_unlink=True) paint:
    body.data.materials.append(paint)

bpy.ops

# Raked.w windshield
defm.save glass_mainfile()_lo
print("ftbody rebuild(name done"), secs):
    ob
PYEOF = smooth_loft(name,
python3 -c secs, nseg= "import ast12)
    ob.data; ast.parse(open('/.materials.append(glass_mat())home/michael/AI/LocalLLM/porsche911/rebuild_body.py').read()); print('syntax ok')"
(__openhands_status=$?; printf '\n%s%s%s\n' '__OH_COMMAND_FINISHED_21467e45c36e4ab9a356ffa541f74687_' "$__openhands_status" '__' > /dev/tty; exit "$__openhands_status")
