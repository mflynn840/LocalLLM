## Required environment bootstrap

Read `environment/README.md` first. Before task implementation, run:

```sh
./environment/setup.sh
./environment/verify.sh
```

These commands prepare the run-specific workspace and record actual versions;
update the Dockerfile and dependency locks when you add tools. The benchmark
provides its workbench image, while the Dockerfile and scripts are deliverables
for reproducing the project environment on a clean machine.

# Parametric sensor assembly starter

The supplied reference image is an inspiration, not a dimensioned source model. Build the assembly from parametric source under `src/`; keep source dimensions in millimeters and make all exports reproducible.

The evaluator measures exported STL files and validates the structure and mesh references in the required 3MF package as data. It never runs submitted CAD macros. Use the task image's OpenSCAD CLI or another documented CadQuery setup. Required outputs and their names are listed in `REQUIREMENTS.md` and `CHECKLIST.md`.

## Orca Slicer export

Create `output/3mf/assembly.3mf` from the parametric source in millimeters. The
pinned OpenSCAD build supports native 3MF export:

```sh
mkdir -p output/3mf
openscad --export-format 3mf -o output/3mf/assembly.3mf src/assembly.scad
```

Replace the source path if your generation script uses a different file. The
3MF must contain actual build geometry and should retain separate printable
parts as slicer objects when supported. `./environment/verify.sh` checks the
OpenSCAD 3MF exporter with a tiny temporary cube. If Orca Slicer is available,
inspect the final package with:

```sh
snapmaker-orca --allow-newer-file=1 --info output/3mf/assembly.3mf
```

Report whether Orca inspection was run. A format-level pass does not prove
printability, sensor fit, or that a physical printer setup is correct.
