## Required environment bootstrap

Read `environment/README.md` first. Before task implementation, run:

```sh
./environment/setup.sh
./environment/verify.sh
```

These commands prepare the run-specific workspace and record actual versions;
update the Dockerfile and dependency locks when you add tools. The benchmark
provides its workbench image, while the Dockerfile and scripts are deliverables
for reproducing the project environment on a clean machine.

# Factory automation game

This React and TypeScript starter is copied to the task workspace root. It uses
the current Vite React template and includes a dependency-free simulation API in
`src/simulation/benchmark.mjs` for deterministic contract testing.

## Setup and checks

```sh
npm ci
npm run dev -- --host 0.0.0.0
npm run build
node --test public_tests/*.test.mjs
```

Implement the simulation independently from rendering and React state. The
public contract tests are expected to fail until the engine APIs are complete.
Add your own unit, integration, end-to-end, and performance tests under `tests/`.

The finished README must document the controls, tutorial, production-chain
walkthrough, local save behavior, supported browser, exact test/build commands,
measured 1,000-entity performance, screenshots, asset attributions, and known
limitations. A compile or DOM screenshot is not evidence that production
mechanics work; complete the browser scenario and preserve its raw results.
