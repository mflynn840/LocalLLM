# Factory automation game delivery checklist

## Environment setup (complete before implementation)

- [ ] Read `environment/README.md` and inspect the base image and dependency locks.
- [ ] Finish the project Dockerfile, setup script, and verification script for the task's actual tools and target architecture.
- [ ] Run `./environment/setup.sh` and `./environment/verify.sh`; retain their measured `reports/environment_setup.json` output.
- [ ] Add ignore rules for generated environments, caches, datasets, checkpoints, model binaries, and other large artifacts.


Check items after implementing and verifying them in the running game. Simulation tests do not replace browser interaction or visual review. Document defects and limitations instead of claiming untested features.

## Project, world, and simulation

- [ ] Provide a locally runnable TypeScript/React browser application with a reproducible dependency lock.
- [ ] Keep simulation state and rules independent of React, rendering, and frame rate.
- [ ] Make `stepWorld` a pure transition: it returns `tick + 1` and leaves the input world unchanged.
- [ ] Generate a 64 × 64 tile world deterministically from a recorded seed.
- [ ] Place finite, inspectable resource deposits and prevent invalid world-generation overlaps.
- [ ] Advance the simulation with a fixed timestep and bounded catch-up after a slow frame.
- [ ] Support pause, resume, and documented simulation speed controls.
- [ ] Track entity IDs, occupancy, footprint, rotation, and removal consistently.
- [ ] Reject out-of-bounds, occupied, unsupported, or unaffordable placements without changing state.
- [ ] Keep resource accounting deterministic and prevent unintended creation or loss.

## Production chain and gameplay

- [ ] Implement miners that extract only from compatible deposits.
- [ ] Implement directional conveyors, rotation, turns, and connected conveyor chains.
- [ ] Move discrete items without duplication; apply backpressure when downstream cells are blocked.
- [ ] Implement smelting with explicit input, output, progress, and capacity rules.
- [ ] Implement assemblers with multiple data-driven recipes and exact input consumption.
- [ ] Implement finite storage inventories and report full/blocked states to the player.
- [ ] Define building costs, starting inventory, placement, rotation, deletion, and demolition refund rules.
- [ ] Provide progressive objectives with visible, testable completion conditions.
- [ ] Demonstrate one complete mine-to-product chain that can be built in a fresh world.
- [ ] Handle invalid actions without crashes, inventory loss, or partially applied state.

## Controls, rendering, and interface

- [ ] Render a tile grid, deposits, buildings, item movement, and conveyor directions clearly.
- [ ] Implement camera pan, zoom, viewport resize, and reversible screen/world coordinate transforms.
- [ ] Show placement preview and a clear invalid-placement reason before committing.
- [ ] Support selection, rotation, deletion, keyboard shortcuts, and mouse controls.
- [ ] Provide a new-game menu and a continue option when a valid save exists.
- [ ] Show a visible, accessible `h1` describing the active world after starting a new game.
- [ ] Provide building selection, resource inventory, selected-building inspection, and production statistics.
- [ ] Provide an interactive tutorial with actionable steps and a way to resume or dismiss it.
- [ ] Provide objectives, pause/speed controls, settings, tooltips, and contextual error feedback.
- [ ] Use a consistent visual system with readable typography, contrast, and responsive layout.
- [ ] Use original or appropriately licensed assets and record attribution/licenses.
- [ ] Animate item transport without making simulation results frame-rate dependent.

## Persistence and recovery

- [ ] Save a versioned schema (`version` or `schemaVersion`, integer) to local storage with seed, tick, inventory, entities, orientations, machine progress, and conveyor contents.
- [ ] Validate saves before loading and handle malformed or unsupported versions without destroying the last good save.
- [ ] Restore the same simulation state and deterministic future after save/load.
- [ ] Handle unavailable or full local storage with a visible error and safe fallback.
- [ ] Test migration behavior for any supported older save version.

## Tests, browser validation, and performance

- [ ] Test resource conservation, mining, transport, backpressure, smelting, and recipes.
- [ ] Test placement, footprint occupancy, rotation, deletion, costs, and refunds.
- [ ] Test seeded world generation and fixed-timestep determinism under different render-frame schedules.
- [ ] Test complete production chains and objective completion.
- [ ] Test save/load round trips, corrupted saves, and schema version handling.
- [ ] Run browser end-to-end tests for the standard play scenario with no uncaught console errors.
- [ ] Support at least 1,000 placed entities and report measured tick and render performance with hardware/browser details.
- [ ] Include `browser`, `hardware`, `viewport`, `seed`, `entity_count`, `warmup_count`, `duration_seconds`, `frame_time_samples_ms`, and `memory_method` in `reports/performance.json`; include at least 1,000 entities, positive duration, and non-empty finite positive frame-time samples. `viewport` must be an object with positive integer `width` and `height` fields.
- [ ] Measure sustained memory and frame-time behavior; state the benchmark method and sample duration.
- [ ] Provide screenshots of the menu, active production line, inspector, objectives, and save/continue flow.
- [ ] Make `03-production-line.png` show the seeded demo actively producing with the tutorial dismissed.
- [ ] Run the production build and full test suite from a clean install.
- [ ] Document setup, controls, scenario walkthrough, measured results, attribution, and limitations.
