# Task: Repair a Real-Time Lock-Free SPSC Queue

Complete environment setup first. Repair `starter/spsc_ring.h` and add a C11 test harness. Use acquire/release atomics only; do not use mutexes or `memory_order_seq_cst`. Preserve the one-slot-empty full/empty convention, cache-line padding, and unsigned wrap-around semantics. Write `reports/memory_ordering.md` explaining the exact ARM reordering caused by downgrading the producer publication store to relaxed.
