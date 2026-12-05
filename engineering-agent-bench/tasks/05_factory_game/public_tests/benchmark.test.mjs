import assert from 'node:assert/strict';
import test from 'node:test';

import {
  createWorld,
  loadWorld,
  placeBuilding,
  saveWorld,
  stepWorld,
  validatePlacement,
} from '../src/simulation/benchmark.mjs';

test('world generation is a seeded 64 by 64 world with variable deposits', () => {
  const first = createWorld(12345);
  assert.equal(first.width, 64);
  assert.equal(first.height, 64);
  assert.equal(first.seed, 12345);
  assert.equal(first.tick, 0);
  assert.ok(Array.isArray(first.entities));
  assert.ok(Array.isArray(first.deposits) && first.deposits.length > 0);
  assert.equal(JSON.stringify(first), JSON.stringify(createWorld(12345)));
  assert.notEqual(JSON.stringify(first.deposits), JSON.stringify(createWorld(12346).deposits));
});

test('invalid placement fails without mutating or replacing world state', () => {
  const world = createWorld(8);
  const before = JSON.stringify(world);
  const request = { type: 'conveyor', x: -1, y: 0, rotation: 0 };
  assert.equal(validatePlacement(world, request).ok, false);
  const result = placeBuilding(world, request);
  assert.equal(result.ok, false);
  assert.equal(typeof result.reason, 'string');
  assert.equal(JSON.stringify(world), before);
  assert.equal(JSON.stringify(result.world), before);
});

test('one fixed simulation step is deterministic and does not read frame time', () => {
  const initial = createWorld(7);
  assert.equal(JSON.stringify(stepWorld(initial)), JSON.stringify(stepWorld(createWorld(7))));
});

test('save-load restores all state and the same deterministic future', () => {
  const world = stepWorld(createWorld(99));
  const loaded = loadWorld(saveWorld(world));
  assert.deepEqual(loaded, world);
  assert.deepEqual(stepWorld(loaded), stepWorld(world));
});
