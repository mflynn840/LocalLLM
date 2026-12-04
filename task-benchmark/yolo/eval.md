Objective acceptance criteria
These should be maintained separately from the agent prompt so that the evaluator controls the scoring.
Criterion	Acceptance threshold
Architecture	YOLO26n
Dataset	COCO 2017, all 80 classes
Actual training	Required
Controlled experiments	At least 3
MLOps pipeline	Executable end to end
ONNX export	Successful
ONNX mAP degradation	≤ 0.5 percentage points
HEF compilation	Successful
HEF target	Hailo-8
HEF mAP retention	≥ 90% of PyTorch baseline
NMS-free inference	Required
Standalone C++ runtime	Required
Physical hardware inference	Required
Sustained inference test	30 minutes
Runtime crashes	Zero during stress test
Hidden regression tests	All passing