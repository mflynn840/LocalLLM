# Adversarial PR Review — Design

The candidate must review a functioning async queue change, not merely fix an exception. The seeded defects are cancellation leaking an acquired semaphore permit, retry reconstruction losing idempotency state, and fan-out retries synchronizing into a thundering herd. A visible `None` issue is included as a decoy. Strong reviews trace ownership and state transitions, give a minimal reproducer, rate impact, and suggest a scoped fix.
