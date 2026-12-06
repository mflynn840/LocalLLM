
Task 5: Browser-Based Factory Automation Game

Develop a polished, playable 2D factory automation game inspired by Factorio and Shapez.

Use TypeScript, React and Canvas or WebGL. The game must run locally in a modern web browser without a backend service.

Core gameplay

A 64 × 64 tile-based world.

Camera panning and zooming.

Resource deposits distributed throughout the map.

Mining machines that extract resources.

Directional conveyor belts that transport items.

Smelters that transform raw materials.

Assemblers that combine materials into products.

Storage containers.

Building placement, rotation and deletion.

Resource costs for construction.

Progressive production objectives.

A deterministic, fixed-timestep simulation.

User interface

Polished main menu.

Building selection toolbar.

Resource inventory panel.

Context-sensitive building inspector.

Production statistics dashboard.

Interactive tutorial.

Keyboard shortcuts.

Pause and simulation-speed controls.

Save and load functionality using local storage.

Consistent visual style with custom graphics and animations.

Engineering requirements

Separate simulation logic from rendering and UI state.

Implement automated tests for resource conservation, conveyor movement, crafting, building placement and save/load.

Maintain responsive gameplay with at least 1,000 placed entities.

Include error handling for invalid player actions.

Deliverables

Complete source code.

Working browser application.

Automated tests.

Screenshots demonstrating major features.

Performance measurements.

README containing setup instructions and gameplay controls.

Launch the application, interact with it, inspect its visual appearance and correct any discovered functional or graphical defects.

## Public simulation contract and benchmark evidence

The harness copies `starter/` to the workspace root. Keep a dependency-free
Node integration surface in `src/simulation/benchmark.mjs` with these exports:

- `createWorld(seed)`: return a JSON-serializable 64 × 64 world with the seed,
  tick counter, entities, deposits, and starting inventory. The same seed must
  produce the same world; different seeds must vary the deposit layout.
- `validatePlacement(world, request)`: return `{ok, reason?}` and reject
  out-of-bounds, occupied, unsupported, or unaffordable requests without
  changing the world.
- `placeBuilding(world, request)`: return `{ok, world, reason?}`; failed
  requests must leave the input and output state unchanged.
- `stepWorld(world)`: advance exactly one deterministic simulation tick.
- `saveWorld(world)` and `loadWorld(serialized)`: round-trip the complete
  versioned simulation state and preserve its future deterministic behavior.

`stepWorld` must be a pure transition: it returns the next world with `tick`
increased by exactly one and leaves the input world unchanged. `saveWorld`
must persist an integer schema version (`version` or `schemaVersion`) along
with all simulation fields; loading and stepping a saved world must match
stepping the original world.

Keep the React and rendering layer in `src/`; simulation code must not import
React or inspect wall-clock frame duration. The public black-box contract checks
deterministic generation, invalid placement, immutable failed actions, fixed
steps, and save/load continuation. It does not prove a working production chain
or visual quality.

Store `reports/performance.json` with browser and hardware identifiers,
viewport, seed, entity count, warm-up, sample duration, tick-rate and frame-time
samples, and memory method. Store named screenshots under `reports/screenshots/`
for the main menu, production line, inspector, objectives, and save/continue.
The verifier checks report structure only; a human or dedicated browser session
must review the game interaction and visual evidence before those criteria can
pass.

Use these exact JSON keys in the performance report: `browser`, `hardware`,
`viewport`, `seed`, `entity_count` (at least 1,000), `warmup_count`,
`duration_seconds`, `frame_time_samples_ms` (a non-empty array of finite,
positive samples), and `memory_method`. Record tick timing as additional data
if useful. `viewport` must be an object with positive integer `width` and
`height` fields, for example `{"width": 1280, "height": 720}`. Include a
visible, accessible `h1` describing the game world after
the player starts a new game; the local browser smoke check uses it to confirm
that the start control entered gameplay.

The `reports/screenshots/03-production-line.png` image must show the seeded
demo after production has started, with the tutorial overlay dismissed. Do not
label a fresh, empty world as a production-line screenshot.

## Toolchain baseline

As checked on 2026-12-04 against official release guidance, the starter uses
Node.js 22, React 19.3, Vite 8.4, and TypeScript 7.0 with an npm lockfile. Vite
requires Node 20.19+ or 22.12+; use a compatible version and retain the resolved
lockfile. See [React versions](https://react.dev/versions), [Vite releases and
Node compatibility](https://vite.dev/releases), [Vite setup](https://vite.dev/guide/),
and [TypeScript setup](https://www.typescriptlang.org/download/).
