## Mandatory first step: set up the project environment

Before changing task code, read `environment/README.md`, inspect the pinned
Dockerfile and lock files, and complete `./environment/setup.sh` followed by
`./environment/verify.sh`. Setup is required work and a hard-scored task
criterion. Update the environment recipe and dependency locks whenever you add
a tool or package. Record measured versions in
`reports/environment_setup.json`; never hand-write a success result. Keep
caches, datasets, checkpoints, model files, build output, and credentials out
of Git. Docker is unavailable inside the benchmark workbench, so setup and
verification prepare the active environment while the Dockerfile is the
reproducible image recipe you deliver.

# Task 2: Parametric Robotics Sensor Assembly

Design a modular, 3D-printable sensor mounting assembly for an autonomous 1:8 scale mobile robot.

Use CadQuery or OpenSCAD to generate the geometry programmatically.

## Mechanical requirements

- Maximum assembly footprint: 180 × 120 mm.
- Maximum assembly height: 150 mm.
- Base mounting plate with four 3.4 mm mounting holes on a 160 × 100 mm rectangular pattern.
- Adjustable stereo camera baseline between 60 and 120 mm.
- Independently removable camera mounting brackets.
- Upper mounting platform for a cylindrical LiDAR sensor with a 75 mm diameter envelope.
- Camera tilt adjustment between -15 and +15 degrees.
- Cable management channels.
- M3 fasteners for assembly.
- Minimum structural wall thickness of 3 mm.
- Minimum moving-part clearance of 0.3 mm.
- Unobstructed forward camera field of view and horizontal LiDAR scanning plane.

## Manufacturing requirements

- Designed for ASA or PETG.
- Compatible with a 0.4 mm nozzle and 0.2 mm layer height.
- Minimize support material.
- All individual components must fit within a 270 × 270 × 270 mm build volume.
- Avoid non-manifold geometry and disconnected structural elements.

## Deliverables

- Parametric CAD source code.
- Individual STL files.
- STEP files where supported.
- Complete assembly visualization.
- Exploded assembly visualization.
- Dimensioned engineering drawings.
- Fastener bill of materials.
- Automated geometry validation script.
- Assembly and printing instructions.

Execute the CAD generation scripts and validate the exported geometry. Verify mounting hole locations, clearances, component dimensions and mesh integrity.

## Required Orca Slicer export

Also export `output/3mf/assembly.3mf` from the parametric assembly source. It must use millimeter units and contain nonempty 3MF build geometry so it can be opened in Orca Slicer; an empty package or renamed STL is not sufficient. The pinned OpenSCAD build supports native export, for example:

```sh
mkdir -p output/3mf
openscad --export-format 3mf -o output/3mf/assembly.3mf src/assembly.scad
```

Use your actual source path if it differs. Preserve printable components as separate objects where the exporter supports it. Run `./environment/verify.sh` to smoke-test the exporter. If the Orca Slicer CLI is available, inspect the final file with `snapmaker-orca --allow-newer-file=1 --info output/3mf/assembly.3mf` and record whether it succeeded. The automated package check does not prove printability or physical fit.

Start from `README.md` in the workspace root. Use the supplied reference image at `assets/image.png` as visual context only; the dimensions in this task and `CHECKLIST.md` are authoritative. The independent evaluator parses STL data without executing submitted CAD source. It also validates the structure and build geometry of the required 3MF package. Keep any unmeasured fit, strength, slicer, or physical-print claims clearly labeled.

![Sensor assembly reference image](assets/image.png)
