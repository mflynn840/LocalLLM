# Multi-File Agentic Streaming Refactor — Design

This task measures sustained repository work rather than isolated function completion. The starter has a tiny eight-module data path: contracts, reader, chunking, validation, aggregation, history, pipeline, and CLI boundary. It contains interacting defects that produce plausible batch results while dropping tails or retaining unbounded history.

The primary invariant is semantic equivalence: concatenating output chunks must preserve source order exactly once, and aggregating any partitioning of a stream must match aggregation of the full stream. The resource invariant is bounded retention: only the latest configured records can remain in the live history. Changes must preserve public imports and avoid broad exception handlers or test weakening.

The harness records tool traces, repeated-action counts, source snapshot, supervisor decisions, and artifact manifests. A rules supervisor can request follow-up work from the public checklist; a human or review model can use the existing manual/model modes. Use experiment repetitions to quantify completion, repair quality, and effort rather than relying on a single run.
