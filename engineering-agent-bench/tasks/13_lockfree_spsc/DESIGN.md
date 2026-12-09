# Lock-Free SPSC Ring Buffer — Design

The producer alone writes the head index and the consumer alone writes the tail index. Publication of a produced element requires release ordering on the producer head store; observation requires acquire ordering on the consumer head load. The inverse acquire/release pair protects slot reuse by the producer. `memory_order_seq_cst` is forbidden: the task tests whether the agent can justify the minimal ordering instead of relying on a global fence.

The report must give the ARM failure scenario if publication becomes relaxed: the consumer can observe the new head before the element payload write becomes visible, then consume stale/uninitialized data. The implementation must use monotonic unsigned indices, a one-slot-empty full condition, cache-line separation, and no signed overflow.
