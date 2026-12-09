# Constrained Nonlinear MPC — Design

The starter controls a unicycle/Ackermann-like planar vehicle with state `(x, y, heading)` and controls `(speed, steering-rate proxy)`. The controller linearizes discrete-time dynamics at the warm-start trajectory. Slew limits belong naturally in an augmented state containing the previous input; simply clipping independent controls after optimization does not enforce `Δu` constraints across horizon steps.

The task must retain hard input/slew limits in normal operation and use an explicit slack/softening policy only when the constrained problem is infeasible under disturbance. The policy must report infeasibility rather than crash or silently violate actuator bounds.
