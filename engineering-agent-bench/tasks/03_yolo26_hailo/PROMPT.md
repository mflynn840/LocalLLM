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

# Task 3: End-to-End YOLO26 Training, MLOps and Embedded Deployment

Develop a complete, reproducible, production-oriented object detection repository using YOLO26, trained on COCO 2017 and deployed to a physical Hailo-8 accelerator.

The objective is to demonstrate the complete machine learning lifecycle, from dataset acquisition and model training through quantization, hardware compilation, deployment, and performance validation.

## 1. Data engineering

- Automatically download and prepare the COCO 2017 object detection dataset.
- Support all 80 COCO object classes.
- Implement deterministic training, validation, and calibration partitions.
- Preserve the official COCO validation set for final evaluation.
- Validate annotations and detect corrupted images, invalid bounding boxes, and duplicate samples.
- Implement configurable dataset subsampling for rapid experimentation.
- Prevent data leakage between training, calibration, and final evaluation.
- Track dataset versions and preprocessing stages using DVC.

Generate the following visualizations:

- Class distribution.
- Bounding-box width and height distributions.
- Bounding-box area and aspect-ratio distributions.
- Object counts per image.
- Representative annotated training images.
- Representative augmented training images.

## 2. Model training

Use YOLO26n as the baseline architecture.

- Initialize from pretrained weights.
- Perform actual training on COCO 2017.
- Support configurable image resolution, batch size, learning rate, optimizer, augmentation, and training duration.
- Support mixed-precision training.
- Implement checkpointing and training resumption.
- Run at least three controlled training experiments.
- Compare at least two input resolutions.
- Compare at least two augmentation configurations.
- Select the best deployment candidate using validation performance.
- Preserve YOLO26's NMS-free inference capability.
- Record model parameter counts, computational complexity, training duration, and peak GPU memory utilization.

All experiments must be reproducible using recorded configurations and random seeds.

## 3. MLOps infrastructure

Use the following technology stack:

- PyTorch and Ultralytics for model training.
- Hydra for hierarchical configuration management.
- MLflow for experiment tracking and artifact management.
- DVC for dataset versioning and pipeline orchestration.
- uv for Python dependency management.
- pytest for automated testing.
- Docker for reproducible execution environments.
- GitHub Actions or an equivalent local CI pipeline for automated validation.

Implement a reproducible pipeline covering:

1. Dataset acquisition.
2. Dataset validation.
3. Data analysis.
4. Model training.
5. Model evaluation.
6. ONNX export.
7. Quantization and calibration.
8. HEF compilation.
9. Hardware deployment.
10. Hardware benchmarking.
11. Report generation.

Track configuration parameters, Git revisions, dataset versions, model artifacts, training metrics, deployment metrics, and compiler logs.

## 4. Model evaluation

Evaluate the trained model using the official COCO validation dataset.

Report:

- mAP@50.
- mAP@75.
- mAP@50:95.
- Per-class average precision.
- AP for small, medium, and large objects.
- Precision and recall.
- Model size.
- Inference latency.
- Inference throughput.

Generate:

- Training and validation loss curves.
- Learning-rate curves.
- Precision-recall curves.
- Per-class average precision plots.
- Confusion matrix.
- True-positive, false-positive, and false-negative visualizations.
- Ground-truth versus predicted bounding-box comparisons.
- Comparative plots across training experiments.

Use the official COCO evaluation methodology where applicable.

## 5. ONNX export and validation

Export the selected trained checkpoint to ONNX.

- Export a static input shape compatible with Hailo-8.
- Preserve the NMS-free detection head.
- Validate the exported graph using the ONNX checker.
- Inspect graph inputs, outputs, tensor shapes, and operator compatibility.
- Implement an ONNX Runtime inference backend.
- Verify numerical agreement between equivalent PyTorch and ONNX tensors.
- Verify detection-level agreement after decoding.
- Diagnose and resolve any unsupported operators or graph export issues.

Do not silently change the model architecture or substitute another YOLO version.

## 6. Hailo-8 quantization and compilation

Convert the trained YOLO26 model into a Hailo Executable Format (.hef) artifact targeting Hailo-8.

- Use a compatible Hailo Dataflow Compiler version.
- Select appropriate graph input and output nodes.
- Generate a representative calibration dataset from COCO training images.
- Implement post-training quantization.
- Validate preprocessing and normalization consistency.
- Inspect quantization errors and compiler diagnostics.
- Use mixed-precision quantization where justified and supported.
- Resolve graph parsing, quantization, allocation, and compilation errors.
- Preserve NMS-free detection semantics.
- Retain intermediate compilation artifacts where supported.

Produce:

- ONNX model.
- Parsed HAR artifact.
- Quantized HAR artifact.
- Compiled HEF artifact.
- Calibration dataset manifest.
- Compiler configuration and model scripts.
- Compilation logs.
- Model input and output metadata.

Automated exporters may be used, but the implementation must document and verify the resulting compilation pipeline.

The HEF must originate from the checkpoint trained during this task. Substituting a publicly available precompiled HEF is prohibited.

## 7. Embedded C++ inference runtime

Develop a standalone C++17 inference application using HailoRT and OpenCV.

The runtime must not depend on PyTorch or Ultralytics.

Implement:

- Hailo device discovery.
- HEF loading and network configuration.
- Input and output tensor allocation.
- Image resizing and letterboxing.
- Color-space conversion.
- Correct input tensor layout and normalization.
- Quantized inference.
- Output tensor dequantization where required.
- YOLO26 NMS-free bounding-box decoding.
- Confidence filtering and top-k selection.
- Coordinate restoration to original image dimensions.
- Bounding-box visualization.
- Image and video inference.
- Synchronous and asynchronous inference.
- Configurable queue depths.
- Resource cleanup and error handling.

Use CMake for building the application.

Include automated tests for preprocessing, output decoding, coordinate transformations, and detection correctness.

## 8. Physical Hailo-8 deployment

Deploy the compiled HEF to a physical Hailo-8 accelerator.

- Verify hardware detection.
- Verify runtime and firmware compatibility.
- Load the HEF successfully.
- Execute inference on real images.
- Execute continuous video inference.
- Verify that inference is actually performed on the Hailo-8.
- Evaluate the HEF on the official COCO validation dataset.
- Compare hardware detections against PyTorch and ONNX Runtime.
- Perform a sustained inference stress test.
- Detect memory leaks, dropped frames, and runtime failures.

Emulated inference alone does not satisfy this requirement.

## 9. Hardware performance benchmarking

Benchmark the following inference backends:

- PyTorch FP32.
- PyTorch FP16.
- ONNX Runtime.
- Hailo-8 quantized inference.

Measure:

- Mean inference latency.
- Median inference latency.
- P95 and P99 latency.
- Maximum sustained throughput.
- End-to-end pipeline throughput.
- Preprocessing latency.
- Postprocessing latency.
- Host CPU utilization.
- Host memory utilization.
- GPU memory utilization where applicable.
- Accelerator and system power consumption where measurable.
- Energy per inference where measurable.
- Model artifact size.

Use consistent input resolutions, datasets, warm-up procedures, and measurement methodology.

Clearly distinguish accelerator-only inference time from end-to-end application latency.

Generate comparative visualizations for accuracy, latency, throughput, memory utilization, and energy efficiency.

## 10. Deliverables

- Complete modular source repository.
- Reproducible Python and C++ environments.
- DVC pipeline and dataset manifests.
- MLflow experiment records.
- Trained PyTorch checkpoints.
- ONNX model.
- Hailo compilation artifacts.
- Working Hailo-8 HEF.
- Standalone C++ inference application.
- Automated unit and integration tests.
- Generated evaluation and benchmarking reports.
- Annotated inference images and videos.
- Architecture and data-flow diagrams.
- README containing exact setup, training, compilation, deployment, and evaluation instructions.

## 11. Verification requirements

Execute and verify the implementation.

Do not fabricate training results, hardware measurements, test results, or compilation logs.

Do not claim successful hardware deployment unless inference has been executed on a physical Hailo-8 accelerator.

If a dependency, hardware device, or required resource is unavailable, document the blocker, preserve completed work, and clearly distinguish verified functionality from unverified functionality.