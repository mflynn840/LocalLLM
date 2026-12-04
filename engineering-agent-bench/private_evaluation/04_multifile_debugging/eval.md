Private evaluator answer key
Keep this information away from the model being tested.
File	Injected defect
preprocessing.py	Incorrect letterbox padding calculation
geometry.py	Width and height swapped during coordinate restoration
backends/onnx.py	Incorrect input normalization
postprocessing.py	Class-agnostic NMS instead of class-aware NMS
tracking.py	Incorrect track expiration condition
utils/timing.py	Missing GPU synchronization
metrics.py	Incorrect aggregation across batches
utils/config.py	Reversed configuration precedence
pipeline.py	Unbounded retention of processed frames

Defect construction
This information belongs in the private evaluator, not in the agent's workspace.
ID	Defect	Affected files	Difficulty
B01	Incorrect letterbox padding	Preprocessing, geometry	Hard
B02	Swapped image dimensions	Geometry, pipeline	Medium
B03	Inconsistent normalization	PyTorch, ONNX backends	Hard
B04	Incorrect class suppression	Postprocessing	Medium
B05	Premature track expiration	Tracking, pipeline	Hard
B06	Asynchronous GPU timing error	Timing, backends	Hard
B07	Incorrect metric aggregation	Metrics, evaluation	Hard
B08	Reversed config precedence	Config, pipeline	Medium
B09	Unbounded frame retention	Pipeline, video loader	Hard