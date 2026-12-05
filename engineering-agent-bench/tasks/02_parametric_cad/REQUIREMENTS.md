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

## Required output contract

- Parametric source must be under `src/` and use OpenSCAD or CadQuery.
- Export individual printable parts under `output/stl/`, plus `output/stl/assembly.stl` for the assembled envelope.
- Export STEP parts/assembly under `output/step/`, dimensioned PDF or SVG drawings under `output/drawings/`, and at least two named renders under `output/renders/` including an exploded view.
- Provide `bom/fasteners.csv` with at least `item` and `quantity` columns and `reports/geometry_validation.json` with a `parts` array.
- Regenerate all outputs from a clean checkout with one documented command.
- Digital STL measurements are independently checked. Printability and physical fit require separate human or physical evidence and are reported as unverified by the automated evaluator.

![alt text](image.png)
