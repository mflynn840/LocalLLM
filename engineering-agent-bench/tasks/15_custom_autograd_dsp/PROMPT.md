# Task: Implement an Analytical Differentiable IIR

Run the PyTorch environment setup before editing. Repair `src/biquad.py` using a custom `torch.autograd.Function`; do not call autograd in `backward`. Derive the reverse-time recurrence and boundary conditions in `reports/autograd_derivation.md`. Add float64 `torch.autograd.gradcheck` tests plus finite boundary cases. Keep coefficients in a stable range for the experiment.
