# Custom Analytical Backward Pass — Design

The task uses a stable real IIR recursion `y[t] = x[t] + a y[t-1]`. The custom `torch.autograd.Function` must implement its forward recurrence and the time-reversed adjoint in `backward` without invoking autograd there. If `q[t]` is upstream gradient, the input adjoint is `λ[t] = q[t] + a λ[t+1]`; the coefficient gradient accumulates `Σ_t λ[t] y[t-1]` with zero initial state. Float64 `gradcheck` is a hard external oracle.
