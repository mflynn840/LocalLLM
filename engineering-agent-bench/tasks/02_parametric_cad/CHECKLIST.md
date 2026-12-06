# Parametric sensor assembly delivery checklist

## Environment setup (complete before implementation)

- [ ] Read `environment/README.md` and inspect the base image and dependency locks.
- [ ] Finish the project Dockerfile, setup script, and verification script for the task's actual tools and target architecture.
- [ ] Run `./environment/setup.sh` and `./environment/verify.sh`; retain their measured `reports/environment_setup.json` output.
- [ ] Confirm the pinned OpenSCAD build passes the 3MF exporter smoke test recorded by `./environment/verify.sh`.
- [ ] Add ignore rules for generated environments, caches, datasets, checkpoints, model binaries, and other large artifacts.


Check items only after verifying the generated geometry or a reproducible command. The checklist does not replace independent mesh, dimension, or fit checks. Do not describe digital clearance checks as proof of physical fit.

## Parametric source and design intent

- [ ] Use CadQuery or OpenSCAD source as the authoritative design; do not submit only mesh files.
- [ ] Centralize dimensions, units, and tolerances in a readable configuration.
- [ ] Document the sensor envelopes, mounting datum, coordinate system, and assumptions.
- [ ] Regenerate every deliverable from a clean checkout with one documented command.
- [ ] Provide deterministic output names and record source/configuration hashes in the report.
- [ ] Include a parameterized variant or test proving that changing dimensions regenerates the assembly.

## Required assembly geometry

- [ ] Keep the assembled footprint within 180 mm × 120 mm and total height within 150 mm.
- [ ] Provide a base plate with four 3.4 mm mounting holes on a 160 mm × 100 mm pattern.
- [ ] Make hole centers, diameters, and pattern independently measurable from the exported geometry.
- [ ] Provide an adjustable stereo-camera baseline spanning 60–120 mm.
- [ ] Make each camera bracket independently removable and provide tilt adjustment from −15° to +15°.
- [ ] Provide a LiDAR mounting surface around a 75 mm diameter sensor envelope.
- [ ] Preserve an unobstructed forward camera view and horizontal LiDAR scan plane.
- [ ] Route and retain cables without crossing moving adjustments or fastener access.
- [ ] Use M3 fastener interfaces with documented head, nut, tool, and insertion clearances.
- [ ] Provide at least 3 mm structural walls and at least 0.3 mm moving-part clearance.
- [ ] Identify the assembly datum and list all included components and fasteners.

## Fit, assembly, and serviceability

- [ ] Show the complete assembly and an exploded view with stable part labels.
- [ ] Verify camera baseline and tilt at both ends and at an intermediate setting.
- [ ] Check interference throughout the adjustment range, including fasteners and sensor envelopes.
- [ ] Demonstrate that the camera brackets can be removed without dismantling the base or LiDAR support.
- [ ] Verify mounting hardware can be installed with common tools after the assembly is built.
- [ ] Provide a dimensioned drawing with datums, critical dimensions, tolerances, and units.
- [ ] Include an itemized fastener bill of materials with quantities and lengths.
- [ ] Document assembly order, required tools, and sensor installation/removal steps.

## Printability and exports

- [ ] Design for ASA or PETG with a 0.4 mm nozzle and 0.2 mm layer height.
- [ ] Fit every individual printable component inside a 270 mm cube.
- [ ] Document print orientation, perimeters, infill, supports, and material-specific cautions.
- [ ] Avoid trapped or inaccessible support material and unsupported features where practical.
- [ ] Export an individual STL for every printable component and identify units and orientation.
- [ ] Export `output/3mf/assembly.3mf` from the parametric source in millimeters; confirm the archive has nonempty build geometry and preserves separate printable objects where supported.
- [ ] If Orca Slicer CLI is available, run `snapmaker-orca --allow-newer-file=1 --info output/3mf/assembly.3mf` and record whether it successfully inspected the file.
- [ ] Export STEP components or assembly where the chosen CAD tool supports it; state any limitation.
- [ ] Ensure each STL has finite coordinates, positive volume, consistent units, and a closed manifold surface.
- [ ] Check that there are no degenerate triangles, duplicate faces, or unintended disconnected shells.
- [ ] Verify the exported bounds and critical hole locations, rather than relying only on source parameters.
- [ ] Include screenshots or renders that identify the camera, LiDAR, adjustment, and mounting interfaces.
- [ ] Include a machine-readable geometry and manufacturing report with pass/fail evidence per check.
- [ ] Distinguish digital inspection from slicer verification and from a physical test print.
- [ ] Do not mark slicing or physical fit as verified merely because the 3MF package structure passes validation.

## Validation and documentation

- [ ] Provide automated tests for dimensions, mounting pattern, adjustment limits, clearances, and part bounds.
- [ ] Provide a mesh-validation command that checks every exported part.
- [ ] Run the tests and generation command from a clean environment and include their actual output.
- [ ] Record CAD-tool version, material assumptions, configuration, and hashes of generated artifacts.
- [ ] Document known risks, unverified field-of-view assumptions, and any physical validation not performed.
