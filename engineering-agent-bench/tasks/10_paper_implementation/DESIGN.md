# CRAIG on CIFAR-100 — Design

This task implements CRAIG from Mirzasoleiman, Bilmes, and Leskovec, arXiv `1906.01827`. It tests whether an agent can translate the paper's gradient approximation and submodular selection method into a practical PyTorch experiment instead of substituting random sampling.

## Required method

Use a small CIFAR-100 classifier with a final linear layer and compute all per-example final-layer gradient embeddings in PyTorch. For cross entropy, the logit gradient is `p_i - e_{y_i}`. The implementation may use this analytic PyTorch tensor expression or `torch.func`/`autograd.grad`, but it must remain in the PyTorch graph/device path and must not call `.backward()` once per example. Construct facility-location similarities from those embeddings, select a fixed-budget coreset greedily, and train selected samples using assignment weights.

## Experimental protocol

Download CIFAR-100 through torchvision into ignored `data/`. Use one fixed seed, the same architecture, optimizer, augmentation, epoch schedule, subset budget, and number of update steps for three arms: full-data, uniform random subset, and CRAIG coreset. The random and CRAIG arms must consume the same number of examples. Recompute CRAIG at the configured refresh interval and record wall time, examples seen, train loss, test accuracy, and subset indices. The default smoke configuration must be CPU-feasible; use a larger profile only for final reporting.

## Failure modes

Common errors are using loss scalars instead of per-example gradients, normalizing across the batch instead of classes, selecting diversity without facility-location coverage, omitting representative weights, and comparing arms with unequal data exposure. The report must discuss the last-layer approximation, class imbalance, coreset refresh frequency, and selection cost.
