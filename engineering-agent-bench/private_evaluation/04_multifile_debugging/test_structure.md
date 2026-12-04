

private_evaluation/
└── task_04/
    ├── reference_solution/
    ├── defect_manifest.json
    ├── patches/
    │   ├── B01.patch
    │   ├── B02.patch
    │   └── ...
    ├── fixtures/
    │   ├── rectangular_images/
    │   ├── overlapping_detections/
    │   ├── tracking_sequences/
    │   ├── batch_predictions/
    │   └── config_overrides/
    └── hidden_tests/
        ├── test_letterbox_roundtrip.py
        ├── test_backend_parity.py
        ├── test_class_aware_nms.py
        ├── test_tracking_occlusion.py
        ├── test_synchronized_timing.py
        ├── test_batch_invariance.py
        ├── test_config_precedence.py
        ├── test_memory_growth.py
        └── test_combined_regressions.py