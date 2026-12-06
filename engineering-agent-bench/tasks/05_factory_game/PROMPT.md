## Mandatory first step: set up the project environment

Before changing task code, read `environment/README.md`, inspect the pinned
Dockerfile and lock files, and complete `./environment/setup.sh` followed by
`./environment/verify.sh`. Setup is required work and a hard-scored task
criterion. Update the environment recipe and dependency locks whenever you add
a tool or package. Record measured versions in
`reports/environment_setup.json`; never hand-write a success result. Keep
caches, datasets, checkpoints, model files, build output, and credentials out
of Git. Docker is unavailable inside the benchmark workbench, so setup and
verification prepare the active environment while the Dockerfile is the
reproducible image recipe you deliver.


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

## Public acceptance details

- `stepWorld(world)` is a pure transition: return the next world with `tick`
  increased by exactly one, without mutating `world`.
- Save data must include an integer `version` or `schemaVersion` and preserve
  all state needed for identical deterministic continuation after loading.
- Include a visible, accessible `h1` that describes the active world after the
  new-game control is selected.
- `reports/performance.json` must use the keys `browser`, `hardware`,
  `viewport`, `seed`, `entity_count`, `warmup_count`, `duration_seconds`,
  `frame_time_samples_ms`, and `memory_method`. Use at least 1,000 entities;
  provide a non-empty array of finite positive frame-time samples and a
  positive duration. `viewport` must be an object with positive integer
  `width` and `height` fields, such as `{"width": 1280, "height": 720}`.
- Keep the exact report and screenshot paths from `REQUIREMENTS.md`, and run
  the browser smoke, end-to-end, production build, and test commands before
  finishing.
- `reports/screenshots/03-production-line.png` must show the seeded demo after
  production has started, with the tutorial overlay dismissed. Do not submit a
  screenshot of an empty world for this path.
