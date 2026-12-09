# Task: Repair a Constrained Receding-Horizon Controller

Set up and verify the environment first. Repair `src/mpc.py`: use discrete-time dynamics/Jacobians, carry the previous control to enforce slew limits, warm-start the next horizon from the prior solution, and return a documented softened solution when a disturbance makes the hard problem infeasible. Add tests and `reports/mpc_design.md` deriving the augmented formulation and comparing nominal/disturbed tracking.
