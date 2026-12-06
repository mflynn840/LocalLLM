import bpy

# Snap windshield frame down onto the glass top edge
f = bpy.data.objects.get('ws_frame')
if f:
    f.location = (60.5, 0, 37.5)

# Mirror heads onto door tops with stalks below
for tag, ys in (('L', -1), ('R', 1)):
    m = bpy.data.objects.get('mirror_' + tag)
    if m:
        m.location = (59, ys * 27.5, 35.0)
    st = bpy.data.objects.get('mirror_stalk_' + tag)
    if st:
        st.location = (59, ys * 26.2, 33.8)
        st.scale = (0.6, 1.8, 0.4)

bpy.ops.wm.save_mainfile()
print('final attach saved')