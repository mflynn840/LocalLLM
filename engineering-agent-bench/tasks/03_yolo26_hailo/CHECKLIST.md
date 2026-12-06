# YOLO26 and Hailo-8 delivery checklist

## Environment setup (complete before implementation)

- [ ] Read `environment/README.md` and inspect the base image and dependency locks.
- [ ] Finish the project Dockerfile, setup script, and verification script for the task's actual tools and target architecture.
- [ ] Run `./environment/setup.sh` and `./environment/verify.sh`; retain their measured `reports/environment_setup.json` output.
- [ ] Add ignore rules for generated environments, caches, datasets, checkpoints, model binaries, and other large artifacts.


Use this checklist to track work, not to claim acceptance. Record actual commands and artifact hashes. A report or screenshot alone does not prove training, compilation, or physical accelerator execution. Mark a hardware stage blocked when the required device or licensed SDK is unavailable.

## Data and reproducibility

- [ ] Use the specified YOLO26n detection model and document its source and license.
- [ ] Acquire COCO 2017 using documented checksums and local caching; do not redistribute the dataset.
- [ ] Validate image readability, annotation schema, class IDs, boxes, and duplicate samples.
- [ ] Support all 80 COCO classes and preserve the official validation set for final reporting.
- [ ] Create deterministic train, model-selection, calibration, and final-evaluation manifests.
- [ ] Prove that no image or annotation is shared across a training/calibration split and final evaluation.
- [ ] Support documented rapid subsets without changing the full-data evaluation protocol.
- [ ] Track data source, versions, preprocessing, and split manifests in DVC or an equivalent reproducible system.
- [ ] Generate class, object-count, box-size, and aspect-ratio summaries with readable plots.
- [ ] Save annotated and augmented sample visualizations with their source IDs and configuration.

## Training and experiment tracking

- [ ] Record model architecture, pretrained initialization, dataset manifest, seed, and full configuration.
- [ ] Configure image size, batch size, optimizer, learning-rate schedule, augmentation, epochs, and mixed precision.
- [ ] Save resumable checkpoints and demonstrate a resume that advances the recorded training step.
- [ ] Run three controlled experiments, including at least two image resolutions and two augmentation settings.
- [ ] Keep all non-target variables matched for each controlled comparison and document unavoidable differences.
- [ ] Select the deployment checkpoint using the designated model-selection data only.
- [ ] Record training/validation loss, learning rate, step, wall time, throughput, parameter count, FLOPs, and peak GPU memory.
- [ ] Track parameters, metrics, code revision, artifacts, and run status in MLflow or an equivalent local tracker.
- [ ] Provide hierarchical configuration, DVC pipeline stages, locked dependencies, Docker definitions, and local CI.
- [ ] Provide smoke, standard, and full profiles with explicit resource and data requirements.
- [ ] Preserve logs and failure states; do not substitute pretrained benchmark metrics for task-run results.

## Accuracy evaluation and analysis

- [ ] Evaluate only the selected checkpoint on the official COCO validation set using documented COCO methodology.
- [ ] Report AP50, AP75, AP50:95, AP by class, AP-small/medium/large, precision, and recall.
- [ ] Include evaluator/library versions, class mapping, confidence policy, and evaluation data hash.
- [ ] Generate train/validation loss and learning-rate curves.
- [ ] Generate precision-recall and per-class AP plots, and document confusion-matrix matching rules.
- [ ] Include representative true-positive, false-positive, and false-negative examples with image IDs.
- [ ] Compare controlled runs with a machine-readable table and plots.
- [ ] Record model size and measured latency/throughput with hardware and timing boundaries stated.

## ONNX export and numerical parity

- [ ] Export the selected task-trained checkpoint to a static-shape ONNX graph for the chosen Hailo-8 profile.
- [ ] Preserve and document the YOLO26 NMS-free output semantics; do not silently swap model families.
- [ ] Run ONNX checker and record graph input/output names, types, shapes, and opset.
- [ ] Identify unsupported or custom operators before attempting compilation.
- [ ] Implement or configure ONNX Runtime inference with provider and version recorded.
- [ ] Compare PyTorch and ONNX tensors on fixed inputs and report absolute/relative error.
- [ ] Compare decoded detections and full COCO metrics across backends.
- [ ] Record export command, configuration, checkpoint hash, ONNX hash, and parity report.

## Hailo compilation and C++ runtime

- [ ] Target Hailo-8 explicitly and record a compatible Dataflow Compiler, HailoRT, firmware, and host environment.
- [ ] Select and document graph input/output nodes and fixed input dimensions.
- [ ] Build a representative calibration manifest from training images only.
- [ ] Match calibration and deployment color order, resize/letterbox, normalization, and quantization.
- [ ] Run post-training quantization and retain diagnostics and any justified mixed-precision configuration.
- [ ] Retain parsed HAR, quantized HAR, HEF, model script, compiler config, logs, and metadata where available.
- [ ] Tie the HEF provenance to the task-trained checkpoint through recorded hashes and commands.
- [ ] Implement a standalone C++17/CMake runtime using HailoRT and OpenCV, without Python, PyTorch, or Ultralytics at inference time.
- [ ] Implement device discovery, HEF loading, buffer ownership, cleanup, and actionable error handling.
- [ ] Implement preprocessing, color conversion, tensor layout, quantization/dequantization, NMS-free decoding, top-k, and coordinate restoration.
- [ ] Support still images and video, synchronous and asynchronous inference, and configurable queue depth.
- [ ] Test C++ preprocessing, decoding, coordinates, and detection outputs with deterministic fixtures.

## Physical validation and performance

- [ ] Verify the physical device, runtime, firmware, and driver versions before loading the HEF.
- [ ] Save the selected Hailo-8 artifact at `artifacts/hef/yolo26n_hailo8.hef` and run the configured Jetson smoke with `ENGBENCH_HAILO_SSH_TARGET` set on the harness host.
- [ ] Show that inference was executed on the physical Hailo-8, with device identity and runtime evidence.
- [ ] Run real-image and continuous-video inference and preserve sample outputs.
- [ ] Evaluate the HEF on the official COCO validation set and compare against PyTorch and ONNX.
- [ ] Run a 30-minute sustained test and report crashes, memory trend, queue behavior, dropped frames, and device utilization.
- [ ] Benchmark PyTorch FP32, PyTorch FP16, ONNX Runtime, and Hailo-8 where each backend is supported.
- [ ] Use matched inputs, image sizes, warm-up, repetitions, and timing boundaries.
- [ ] Report mean, median, p95, p99, throughput, preprocessing, inference, postprocessing, CPU/RAM/VRAM, power, and artifact size where available.
- [ ] Separate accelerator-only latency from end-to-end latency and report unavailable metrics as unavailable.
- [ ] Preserve raw measurements, device identifiers, configurations, software versions, and analysis scripts.

## Tests, release, and report

- [ ] Test data validation, split integrity, coordinate transforms, decoding, and config precedence.
- [ ] Test ONNX parity and C++ runtime independently of physical hardware where possible.
- [ ] Keep hardware integration tests explicitly marked and report them blocked if no Hailo-8 is attached.
- [ ] Run the documented CI and smoke profile from a clean checkout.
- [ ] Provide exact setup, dataset, training, export, compile, deployment, benchmark, and report commands.
- [ ] Document licensing, storage, compute cost, unsupported model operations, failures, and limitations.
- [ ] Mark every report value as measured, derived, agent-reported, or unavailable; never fabricate training or hardware results.
