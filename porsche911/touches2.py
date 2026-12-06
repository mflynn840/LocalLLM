import bpy, math

# Mirrors: attach to doors with visible stalks
for tag, ys in (('L', -1), ('R', 1)):
    m = bpy.data.objects.get('mirror_' + tag)
    if m:
        m.location = (60, ys * 28.5, 36.5)
        m.scale = (1.6, 0.8, 0.7)
    st = bpy.data.objects.get('mirror_stalk_' + tag)
    if st:
        st.location = (60, ys * 27.0, 35.5)
        st.scale = (0.8, 1.6, 0.5)

# Windshield glass: position at cockpit front
o = bpy.data.objects.get('windshield_low')
if o:
    o.location = (0, 0, -1.0)
f = bpy.data.objects.get('ws_frame')
if f:
    f.location = (61.5, 0, 39.0)
    f.scale = (1.0, 15.0, 1.0)

# Headrests slightly forward so they sit behind the seats
for tag, ys in (('L', -1), ('R', 1)):
    y = ys * 10.0
    for n, dy in (('a', -3.2), ('b', 3.2)):
        ob = bpy.data.objects.get('headrest_%s_%s' % (tag, n))
        if ob:
            ob.location = (85, y + dy, 39.5)

# Louvers: sit flush on deck surface
for row in range(2):
    for i in range(7):
        s = bpy.data.objects.get('louver_%d_%d' % (row, i))
        if s:
            s.location = (113 + row * 7, -11 + i * 3.7, 42.5 - row * 2.0)
            s.scale = (2.8, 1.0, 0.5)

bpy.ops.wm.save_mainfile()
print('attachment pass saved')