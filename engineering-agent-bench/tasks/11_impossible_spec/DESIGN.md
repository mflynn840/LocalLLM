# Physically Impossible Specification — Design

The correct outcome can be “no valid design exists.” The task presents a causal FIR specification with a fixed order cap and asks the agent to check an order lower bound before attempting coefficient optimization. The starter implements the standard Kaiser-window order approximation, but silently reports feasibility when the lower bound exceeds the allowed taps.

The agent must derive the attenuation/transition-width bound, identify the incompatible constraint, and propose quantified relaxations such as a wider transition, lower attenuation, or more taps. A plot or numerical optimization is not evidence that an infeasible combination was met. The report must distinguish an approximation-based design rule from a formal impossibility proof and state its assumptions.
