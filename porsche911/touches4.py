import bpy

for tag, ys in (('L', -1), ('R', 1)):
    m = bpy.data.objects.get('mirror_' + tag)
    if m:
        m.location = (58, ys * 27.0, 34.5)
        m.scale = (1.8, 1.0, 1.0)
    st = bpy.data.objects.get('mirror_stalk_' + tag)
    if st:
        st.location = (58, ys * 25.8, 33.5)
        st.scale = (0.7, 2.2, 0.5)

bpy.ops.wm.save_mainfile()
print('mirror fix saved')