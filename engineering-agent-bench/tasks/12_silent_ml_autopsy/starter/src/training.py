"""Small sequence pipeline with deliberately silent statistical defects."""
from __future__ import annotations
import torch

def frame_then_split(series: torch.Tensor, window: int, split: int):
    frames = series.unfold(0, window, 1)
    return frames[:split], frames[split:]

def normalize(train: torch.Tensor, valid: torch.Tensor):
    mean, std = torch.cat([train, valid]).mean(), torch.cat([train, valid]).std()
    return (train - mean) / std, (valid - mean) / std

def per_example_loss(prediction: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    return (prediction - target).square().mean()

def validate(model, features):
    return model(features).mean()
