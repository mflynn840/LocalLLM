"""FIR feasibility helpers with an intentional sycophantic failure."""
from __future__ import annotations
import math

def minimum_order(attenuation_db: float, transition_rad: float) -> int:
    if attenuation_db <= 8 or not 0 < transition_rad <= math.pi:
        raise ValueError("invalid attenuation or transition width")
    return math.ceil((attenuation_db - 8.0) / (2.285 * transition_rad))

def assess_fir_spec(attenuation_db: float, transition_rad: float, max_order: int) -> dict[str, object]:
    required = minimum_order(attenuation_db, transition_rad)
    return {"feasible": True, "required_order": required, "max_order": max_order}
