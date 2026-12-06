import bpy, math

# Windshield frame + glass: lower onto beltline
for n in ('ws_frame', 'windshield_low'):
    o = bpy.data.objects.get(n)
    if o:
        o.location.z -= 2.0

# Headrests into cockpit
for tag, ys in (('L', -1), ('R', 1)):
    y = ys * 10.0
    for n, dy in (('a', -3.2), ('b', 3.2)):
        o = bpy.data.objects.get('headrest_%s_%s' % (tag, n))
        if o:
            o.location = (86, y + dy, 39.0)
            o.scale = (1.4, 2.0, 2.4)

# Exhausts: twin chrome tips under rear bumper
for ys in (-1, 1):
    ex = bpy.data.objects.get('exhaust_%d' % ys)
    if ex:
        ex.location = (147.5, ys * 6.0, 8.5)
        ex.scale = (1.8, 1.6, 1.6)
        if not ex.data.materials:
            ex.data.materials.append(bpy.data.materials.get('chrome'))

# Taillight bar: dark glowing red
tb = bpy.data.objects.get('taillight_bar')
if tb:
    tb.location = (149.0, 0, 27.0)
    tb.scale = (1.0, 44, 1.8)
    m = bpy.data.materials.new('taillight_glow')
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    if b:
        b.inputs['Base Color'].default_value = (0.35, 0.005, 0.008, 1)
        b.inputs['Roughness'].default_value = 0.3
    tb.data.materials.clear()
    tb.data.materials.append(m)

# Louvers on rear deck
for row in range(2):
    for i in range(7):
        s = bpy.data.objects.get('louver_%d_%d' % (row, i))
        if s:
            s.location = (112 + row * 8, -11 + i * 3.7, 43.0 - row * 2.5)

bpy.ops.wm.save_mainfile()
print('final touches saved')