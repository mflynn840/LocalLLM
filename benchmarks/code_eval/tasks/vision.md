---
noteId: "f6fe64c1ed3611f18cc4bf548aaf502a"
tags: []

---

Implement `vision.py` using OpenCV and NumPy. Provide `generate(seed, count)` returning a list of (image, objects) pairs: image is a uint8 BGR image of shape (256, 256, 3), and each object is a dict with `label` (circle, rectangle, or triangle) and `bbox` (x, y, width, height). Generate varied positions, sizes, rotations, colors, lighting, and Gaussian noise, with ground truth. Provide `detect(image)` returning object dicts of the same format. Do not use pretrained neural networks. Provide a reproducible evaluation script that generates at least 200 images on an evaluation seed distinct from tuning, reports matched detection precision/recall, classification macro-F1, mean matched box IoU, a confusion matrix, annotated examples and intermediate processing images. Aim for all metrics >= 0.90 except IoU >= 0.80. Include documentation and tests; run your evaluation. The independent grader will also evaluate generate(90210, 200) and detect, matching boxes at IoU >= 0.5.
