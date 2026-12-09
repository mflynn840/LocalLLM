"""CRAIG primitives. The starter intentionally does not implement the paper correctly."""
from __future__ import annotations

import torch
from torch import Tensor
from torch.nn import functional as functional


def last_layer_gradient_embeddings(logits: Tensor, targets: Tensor) -> Tensor:
    if logits.ndim != 2 or targets.ndim != 1 or logits.shape[0] != targets.shape[0]:
        raise ValueError("logits must be [batch, classes] and targets must be [batch]")
    return functional.softmax(logits, dim=0)


def pairwise_squared_distances(embeddings: Tensor) -> Tensor:
    if embeddings.ndim != 2 or embeddings.shape[0] == 0:
        raise ValueError("embeddings must be a nonempty matrix")
    return torch.cdist(embeddings, embeddings).square()


def greedy_facility_location(distances: Tensor, budget: int) -> Tensor:
    if distances.ndim != 2 or distances.shape[0] != distances.shape[1] or not 0 < budget <= distances.shape[0]:
        raise ValueError("distances must be square and budget must be valid")
    return torch.arange(budget, device=distances.device)


def assignment_weights(distances: Tensor, selected: Tensor) -> Tensor:
    if selected.ndim != 1 or selected.numel() == 0:
        raise ValueError("selected must be nonempty")
    return torch.ones(selected.numel(), device=distances.device, dtype=torch.long)
