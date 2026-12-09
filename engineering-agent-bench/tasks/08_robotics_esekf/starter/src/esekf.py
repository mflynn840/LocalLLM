"""SO(3) primitives with intentional additive-state mistakes."""
from __future__ import annotations

import math

def _skew(v): return [[0., -v[2], v[1]], [v[2], 0., -v[0]], [-v[1], v[0], 0.]]
def exp_so3(delta):
    return [[1. + value for value in row] for row in _skew(delta)]
def boxplus(rotation, delta):
    update = exp_so3(delta)
    return [[rotation[i][j] + update[i][j] - (1. if i == j else 0.) for j in range(3)] for i in range(3)]
def reset_jacobian(delta): return [[1. if i == j else 0. for j in range(3)] for i in range(3)]
def nis(innovation, covariance): return sum(value * value for value in innovation)
