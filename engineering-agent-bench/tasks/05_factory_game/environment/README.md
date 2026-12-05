---
noteId: "3c011250f02711f183918954e5cd901b"
tags: []

---

# Factory game browser environment

From the harness repository root, build the pinned task image with:

```sh
bash tasks/05_factory_game/environment/setup.sh
```

The setup script reads the base image digest from `base-image.lock`, pins the
Chromium and system package versions, and installs the pinned `playwright-core`
runtime from this directory's npm lockfile. Chromium is provided by the image;
Playwright does not download a second browser. Candidate dependencies are
installed from the submitted lockfile with `npm ci`.

The independent evaluator runs workers in isolated containers with no network,
a read-only submission mount, bounded memory, CPU, processes, scratch space, and
output. For a built `dist/index.html`, its Chromium smoke check opens the menu,
starts a world, checks for a visible grid, checks horizontal overflow at mobile
width, and records uncaught page, console, or network errors. It writes menu and
world screenshots under `evaluation/browser-smoke/` in that run's result
directory.

This automated smoke check does not prove a complete mine-to-product chain,
save/load gameplay, performance, or visual quality. Those remain separate
checklist items and human review gates.
