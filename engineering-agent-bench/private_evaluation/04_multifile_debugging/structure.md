04_multifile_debugging/
├── README.md
├── pyproject.toml
├── uv.lock
├── configs/
│   ├── default.yaml
│   ├── inference.yaml
│   └── evaluation.yaml
├── src/
│   └── edge_inference/
│       ├── pipeline.py
│       ├── preprocessing.py
│       ├── postprocessing.py
│       ├── geometry.py
│       ├── tracking.py
│       ├── metrics.py
│       ├── visualization.py
│       ├── backends/
│       │   ├── base.py
│       │   ├── pytorch.py
│       │   └── onnx.py
│       ├── data/
│       │   ├── image_loader.py
│       │   └── video_loader.py
│       └── utils/
│           ├── config.py
│           ├── timing.py
│           └── logging.py
├── models/
│   ├── detector.pt
│   └── detector.onnx
├── assets/
│   ├── images/
│   ├── videos/
│   └── annotations/
├── tests/
│   ├── test_preprocessing.py
│   ├── test_postprocessing.py
│   ├── test_tracking.py
│   └── test_pipeline.py
├── scripts/
│   ├── run_inference.py
│   ├── evaluate.py
│   └── benchmark.py
└── reports/
    └── known_issues.md