# Frozen Paper Manifest: CRAIG

| Field | Value |
| --- | --- |
| Paper | *Coresets for Data-efficient Training of Machine Learning Models* |
| Authors | Baharan Mirzasoleiman, Jeff Bilmes, Jure Leskovec |
| arXiv | `1906.01827v3` |
| Published | ICML 2020; arXiv record originally submitted 2019-06-05, revised 2020-11-16 |
| Method | CRAIG (Coresets for Accelerating Incremental Gradient descent) |
| Source | `https://arxiv.org/abs/1906.01827` |
| Author implementation | Not supplied to the agent |

## Task-relevant method packet

CRAIG chooses a subset whose weighted gradients approximate the full training gradient. For deep classifiers with a softmax cross-entropy final layer, use the per-example gradient with respect to the logits / final-layer input:

```text
g_i = softmax(logits_i) - one_hot(y_i)
```

Build pairwise dissimilarity `d(i, j) = ||g_i - g_j||²`, convert it to a nonnegative similarity such as `s(i, j) = max(d) - d(i, j)`, and greedily maximize facility location `F(S) = Σ_i max_{j∈S} s(i, j)` under a fixed budget. Each representative gets the count of examples assigned to its nearest selected representative. Recompute the coreset after a documented update interval; do not claim the paper's convex convergence proof for the non-convex CIFAR-100 experiment.
