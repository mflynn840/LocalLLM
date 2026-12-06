02_parametric_cad/
├── README.md
├── pyproject.toml
├── configs/
│   ├── dimensions.yaml
│   ├── tolerances.yaml
│   ├── sensor_dimensions.yaml
│   └── print_settings.yaml
├── src/
│   └── sensor_mount/
│       ├── components/
│       │   ├── base_plate.py
│       │   ├── vertical_support.py
│       │   ├── stereo_rail.py
│       │   ├── camera_carriage.py
│       │   ├── tilt_bracket.py
│       │   ├── lidar_platform.py
│       │   └── cable_clip.py
│       ├── hardware/
│       │   ├── fasteners.py
│       │   └── sensor_envelopes.py
│       ├── assemblies/
│       │   ├── full_assembly.py
│       │   └── exploded_assembly.py
│       ├── validation/
│       │   ├── dimensions.py
│       │   ├── clearances.py
│       │   ├── interference.py
│       │   ├── field_of_view.py
│       │   └── mesh_integrity.py
│       └── export/
│           ├── stl_export.py
│           ├── step_export.py
│           └── drawing_export.py
├── scripts/
│   ├── generate.py
│   ├── validate.py
│   └── render.py
├── tests/
│   ├── test_dimensions.py
│   ├── test_meshes.py
│   ├── test_assembly.py
│   └── test_adjustment.py
├── output/
│   ├── stl/
│   ├── 3mf/
│   ├── step/
│   ├── drawings/
│   └── renders/
├── bom/
│   └── fasteners.csv
└── reports/
    ├── geometry_validation.json
    └── manufacturing_report.md
