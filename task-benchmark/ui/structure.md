05_factory_game/
├── README.md
├── package.json
├── package-lock.json
├── tsconfig.json
├── vite.config.ts
├── index.html
├── public/
│   ├── sprites/
│   ├── textures/
│   ├── icons/
│   └── audio/
├── src/
│   ├── main.tsx
│   ├── App.tsx
│   ├── engine/
│   │   ├── GameEngine.ts
│   │   ├── GameLoop.ts
│   │   ├── World.ts
│   │   ├── Grid.ts
│   │   └── EventBus.ts
│   ├── entities/
│   │   ├── Entity.ts
│   │   ├── Miner.ts
│   │   ├── Conveyor.ts
│   │   ├── Smelter.ts
│   │   ├── Assembler.ts
│   │   └── Storage.ts
│   ├── systems/
│   │   ├── MiningSystem.ts
│   │   ├── ConveyorSystem.ts
│   │   ├── ProductionSystem.ts
│   │   ├── InventorySystem.ts
│   │   └── ObjectiveSystem.ts
│   ├── rendering/
│   │   ├── Renderer.ts
│   │   ├── Camera.ts
│   │   ├── SpriteAtlas.ts
│   │   ├── Animation.ts
│   │   └── GridRenderer.ts
│   ├── controls/
│   │   ├── InputManager.ts
│   │   ├── PlacementController.ts
│   │   └── CameraController.ts
│   ├── ui/
│   │   ├── MainMenu.tsx
│   │   ├── GameCanvas.tsx
│   │   ├── Toolbar.tsx
│   │   ├── InventoryPanel.tsx
│   │   ├── BuildingInspector.tsx
│   │   ├── ProductionDashboard.tsx
│   │   ├── Tutorial.tsx
│   │   └── SettingsMenu.tsx
│   ├── state/
│   │   └── gameStore.ts
│   ├── persistence/
│   │   ├── Serializer.ts
│   │   └── SaveManager.ts
│   ├── data/
│   │   ├── recipes.ts
│   │   ├── resources.ts
│   │   └── buildings.ts
│   └── styles/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── performance/
│   └── e2e/
├── scripts/
│   └── benchmark.ts
└── reports/
    ├── screenshots/
    ├── performance.json
    └── test_results.json