03_yolo26_hailo/
├── README.md
├── pyproject.toml
├── uv.lock
├── dvc.yaml
├── dvc.lock
├── params.yaml
├── Makefile
├── configs/
│   ├── config.yaml
│   ├── data/
│   │   ├── coco2017.yaml
│   │   └── calibration.yaml
│   ├── model/
│   │   └── yolo26n.yaml
│   ├── training/
│   │   ├── baseline.yaml
│   │   └── experiments.yaml
│   ├── export/
│   │   └── onnx.yaml
│   ├── hailo/
│   │   ├── compiler.yaml
│   │   ├── quantization.yaml
│   │   └── runtime.yaml
│   └── profiles/
│       ├── smoke.yaml
│       ├── standard.yaml
│       └── full.yaml
├── src/
│   └── detection/
│       ├── data/
│       │   ├── download.py
│       │   ├── validation.py
│       │   ├── partition.py
│       │   ├── preprocessing.py
│       │   └── calibration.py
│       ├── training/
│       │   ├── trainer.py
│       │   ├── experiments.py
│       │   └── callbacks.py
│       ├── evaluation/
│       │   ├── coco_evaluator.py
│       │   ├── metrics.py
│       │   ├── error_analysis.py
│       │   └── backend_comparison.py
│       ├── visualization/
│       │   ├── dataset_plots.py
│       │   ├── training_plots.py
│       │   ├── detection_plots.py
│       │   └── benchmark_plots.py
│       ├── tracking/
│       │   └── mlflow_tracker.py
│       ├── export/
│       │   ├── onnx_export.py
│       │   ├── graph_validation.py
│       │   └── numerical_parity.py
│       ├── hailo/
│       │   ├── parser.py
│       │   ├── optimizer.py
│       │   ├── compiler.py
│       │   ├── metadata.py
│       │   └── hardware_validation.py
│       └── backends/
│           ├── pytorch_backend.py
│           ├── onnx_backend.py
│           └── hailo_backend.py
├── runtime/
│   ├── CMakeLists.txt
│   ├── include/
│   │   ├── hailo_backend.hpp
│   │   ├── preprocessing.hpp
│   │   ├── decoder.hpp
│   │   └── pipeline.hpp
│   ├── src/
│   │   ├── hailo_backend.cpp
│   │   ├── preprocessing.cpp
│   │   ├── decoder.cpp
│   │   ├── pipeline.cpp
│   │   ├── benchmarking.cpp
│   │   └── main.cpp
│   └── tests/
├── model_scripts/
│   └── yolo26n.alls
├── scripts/
│   ├── prepare_data.sh
│   ├── train.sh
│   ├── evaluate.sh
│   ├── export.sh
│   ├── compile_hef.sh
│   └── benchmark_hardware.sh
├── tests/
│   ├── unit/
│   ├── integration/
│   └── hardware/
├── docker/
│   ├── Dockerfile.training
│   └── Dockerfile.compiler
├── .github/
│   └── workflows/
│       └── ci.yaml
├── artifacts/
│   ├── checkpoints/
│   ├── onnx/
│   ├── har/
│   ├── hef/
│   └── manifests/
├── mlruns/
└── reports/
    ├── training/
    ├── accuracy/
    ├── hardware/
    └── figures/