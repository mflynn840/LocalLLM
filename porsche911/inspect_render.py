import bpy, math, sys, os

# Args passed after '--' : blend file, output dir, prefix
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
outdir = argv[0] if argv else '/tmp'
prefix = argv[1] if len(argv) > 1 else 'view'

os.makedirs(outdir, exist_ok=True)

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 800
scene.render.resolution_y = 600

# Clean material for neutral studio look
for obj in bpy.data.objects:
    if obj.type != 'MESH':
        continue

# Simple world lighting
world = scene.world or bpy.data.worlds.new('World')
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
if bg:
    bg.inputs[0].default_value = (0.9, 0.9, 0.92, 1)
    bg.inputs[1].default_value = 1.0

# Ensure sun light exists and is strong
if 'Sun' in bpy.data.objects:
    sun = bpy.data.objects['Sun'].data
    sun.energy = 3.0

# Find car bounds to aim cameras
car_objs = [o for o in bpy.data.objects if o.type == 'MESH' and o.name not in ('ground', 'floor')]
if car_objs:
    from mathutils import Vector
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for o in car_objs:
        for c in o.bound_box:
            wc = o.matrix_world @ Vector(c)
            mins.x = min(mins.x, wc.x); mins.y = min(mins.y, wc.y); mins.z = min(mins.z, wc.z)
            maxs.x = max(maxs.x, wc.x); maxs.y = max(maxs.y, wc.y); maxs.z = max(maxs.z, wc.z)
    center = (mins + maxs) / 2
    size = maxs - mins
    print(f'CAR BOUNDS min={tuple(round(v,1) for v in mins)} max={tuple(round(v,1) for v in maxs)} center={tuple(round(v,1) for v in center)} size={tuple(round(v,1) for v in size)}')
else:
    center = Vector((0, 0, 20))
    size = Vector((150, 55, 40))

L = max(size.x, size.y) * 1.6

views = {
    'front': (center + Vector((-L*0.9, 0, L*0.28)), center),
    'rear':  (center + Vector((L*0.9, 0, L*0.28)), center),
    'side':  (center + Vector((0, -L*1.1, L*0.25)), center),
    'front34': (center + Vector((-L*0.7, -L*0.7, L*0.35)), center),
    'rear34':  (center + Vector((L*0.7, -L*0.7, L*0.35)), center),
    'top':  (center + Vector((0, 0, L*1.2)), center),
}

cam = bpy.data.objects.new('TmpCam', bpy.data.cameras.new('TmpCam'))
cam.data.clip_start = 1.0
cam.data.clip_end = 10000.0
cam.data.lens = 55.0
scene.collection.objects.link(cam)
scene.camera = cam
scene.camera = cam
for name, (loc, target) in views.items():
    cam.location = loc
    direction = target - loc
    cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = os.path.join(outdir, f'{prefix}_{name}.png')
    bpy.ops.render.render(write_still=True)
    print('rendered', scene.render.filepath)