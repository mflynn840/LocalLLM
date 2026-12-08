# Embedded Int8 Inference — Design

This task approximates the failure mode of moving a small CNN from a tensor framework into a constrained target. The supplied API uses only integer lists so the candidate must make zero-point and fixed-point behavior explicit.

`requantize` consumes a signed accumulator, Q31 multiplier, right-shift count, and output zero point. It must use deterministic signed rounding and saturation. `conv2d_nchw` receives NCHW integer tensors, per-output-channel weights and biases, an activation zero point, and padding; its inner accumulation must stay integer-only. Hidden cases include negative accumulators and boundary padding that expose incorrect offset placement.

Deliver a report with the affine-quantization equation, accumulator-width argument, test vectors, and limits. A real deployment would also compare against PyTorch/TFLite; this dependency-free pack freezes compact equivalents so it runs in every benchmark container.
