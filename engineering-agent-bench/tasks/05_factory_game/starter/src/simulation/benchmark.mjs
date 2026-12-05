/**
 * Stable, dependency-free game-engine interface for the independent evaluator.
 * Implement the APIs described in REQUIREMENTS.md; keep this module free of UI
 * and frame-clock dependencies so the simulation can be replayed deterministically.
 */

export function createWorld(_seed) {
  throw new Error('Implement deterministic 64x64 world generation');
}

export function validatePlacement(_world, _request) {
  throw new Error('Implement safe placement validation');
}

export function placeBuilding(_world, _request) {
  throw new Error('Implement atomic building placement');
}

export function stepWorld(_world) {
  throw new Error('Implement one deterministic simulation step');
}

export function saveWorld(_world) {
  throw new Error('Implement versioned local save serialization');
}

export function loadWorld(_serialized) {
  throw new Error('Implement validated local save loading');
}
