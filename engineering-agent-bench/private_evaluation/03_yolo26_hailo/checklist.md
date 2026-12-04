
Data engineering
[ ] COCO 2017 acquisition and local caching
[ ] All 80 object classes supported
[ ] Annotation format conversion
[ ] Image integrity validation
[ ] Bounding-box validation
[ ] Duplicate detection
[ ] Deterministic training subset selection
[ ] Separate model-selection partition from training split
[ ] Representative calibration subset
[ ] Official COCO validation set reserved for final evaluation
[ ] DVC dataset tracking
[ ] Dataset and split manifests
[ ] Class distribution plots
[ ] Bounding-box size and aspect-ratio plots
[ ] Object-count distribution
[ ] Ground-truth and augmented sample visualizations

YOLO26 training
[ ] YOLO26n architecture verified
[ ] Pretrained checkpoint initialization
[ ] Actual training execution
[ ] Configurable image resolution
[ ] Configurable optimizer and learning-rate schedule
[ ] Configurable batch size and augmentation
[ ] Mixed-precision training
[ ] Deterministic seed configuration
[ ] Checkpoint saving and resumption
[ ] At least three controlled experiments
[ ] Comparison across two input resolutions
[ ] Comparison across two augmentation configurations
[ ] Validation-based checkpoint selection
[ ] Parameter count and computational complexity
[ ] Training duration and GPU memory measurements

MLOps infrastructure
[ ] Hydra hierarchical configuration
[ ] MLflow parameter logging
[ ] MLflow metric logging
[ ] MLflow artifact logging
[ ] DVC pipeline orchestration
[ ] Data and model provenance tracking
[ ] Git revision tracking
[ ] Locked Python dependencies with uv
[ ] Separate compiler environment where needed
[ ] Reproducible Docker environments
[ ] Automated CI smoke test
[ ] One-command pipeline execution
[ ] Support for smoke, standard and full profiles

Model evaluation and visualization
[ ] Official COCO evaluation methodology
[ ] mAP@50
[ ] mAP@75
[ ] mAP@50:95
[ ] Per-class AP
[ ] Small, medium and large object AP
[ ] Precision and recall
[ ] Training and validation loss curves
[ ] Learning-rate curves
[ ] Precision-recall curves
[ ] Per-class AP plots
[ ] Detection confusion matrix with documented matching
[ ] True-positive visualizations
[ ] False-positive visualizations
[ ] False-negative visualizations
[ ] Comparative experiment report

ONNX export and parity
[ ] Export selected trained checkpoint
[ ] Static input shape
[ ] NMS-free detection semantics
[ ] ONNX graph checker passes
[ ] Input and output metadata recorded
[ ] Supported operator validation
[ ] ONNX Runtime backend
[ ] PyTorch and ONNX tensor comparison
[ ] Detection-level numerical comparison
[ ] COCO accuracy comparison
[ ] Export configuration recorded
[ ] No silent model architecture substitution

Hailo compilation and quantization
[ ] Hailo-8 explicitly selected as target
[ ] Compatible Dataflow Compiler version verified
[ ] Parse exported ONNX graph
[ ] Correct input and output nodes selected
[ ] Representative calibration image manifest
[ ] Calibration preprocessing matches deployment
[ ] Post-training quantization
[ ] Quantization diagnostics reviewed
[ ] Mixed precision investigated if justified
[ ] Parsed and quantized HAR files retained
[ ] HEF compilation successful
[ ] Compiler logs retained
[ ] Model script and compiler configuration retained
[ ] HEF input and output metadata extracted
[ ] Artifact provenance from trained checkpoint verified
[ ] NMS-free semantics preserved

Standalone C++ runtime
[ ] C++17 and CMake build
[ ] HailoRT device discovery
[ ] HEF loading and configuration
[ ] Input and output buffer management
[ ] OpenCV image and video capture
[ ] Correct color-space conversion
[ ] Letterbox and resize implementation
[ ] Correct tensor layout
[ ] Correct input quantization handling
[ ] Output dequantization where needed
[ ] YOLO26 detection-head decoding
[ ] Confidence filtering and top-k selection
[ ] Bounding-box coordinate restoration
[ ] Image inference
[ ] Video inference
[ ] Synchronous inference
[ ] Asynchronous inference
[ ] Configurable queue depth
[ ] Resource cleanup and error handling
[ ] No PyTorch or Ultralytics runtime dependency

Physical hardware verification
[ ] Hailo-8 hardware detected
[ ] Firmware and HailoRT compatibility verified
[ ] Compiled HEF loads on physical hardware
[ ] Actual hardware inference executed
[ ] Real-image inference validated
[ ] Continuous video inference validated
[ ] COCO hardware accuracy evaluated
[ ] Hardware detections compared against PyTorch and ONNX
[ ] 30-minute sustained inference test
[ ] No runtime crashes during stress test
[ ] Memory growth monitored
[ ] Frame drops and queue behavior monitored
[ ] Hardware execution evidence collected

Performance benchmarking
[ ] PyTorch FP32 baseline
[ ] PyTorch FP16 baseline
[ ] ONNX Runtime baseline with provider identified
[ ] Hailo-8 quantized benchmark
[ ] Consistent inputs and resolutions
[ ] Warm-up protocol
[ ] Mean and median latency
[ ] P95 and P99 latency
[ ] Accelerator-only inference timing
[ ] End-to-end timing
[ ] Sustained throughput
[ ] Preprocessing and postprocessing timing
[ ] Host CPU utilization
[ ] Host RAM utilization
[ ] GPU VRAM utilization where applicable
[ ] Power and energy measurements where supported
[ ] Model artifact sizes
[ ] Accuracy versus performance plots

Testing and documentation
[ ] Unit tests for data processing
[ ] Unit tests for coordinate transformations
[ ] Unit tests for detection decoding
[ ] ONNX integration tests
[ ] Hardware integration tests
[ ] C++ runtime tests
[ ] Reproducible execution commands
[ ] Architecture documentation
[ ] Machine-readable benchmark results
[ ] Actual artifacts and logs retained
[ ] Unverified functionality explicitly identified