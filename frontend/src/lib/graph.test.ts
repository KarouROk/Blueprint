import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  borderPoint,
  buildEdges,
  buildNodes,
  edgeOffsets,
  organicLayout,
  tidyLayout,
  transitionGeometry,
} from './graph';
import { createSpec } from './spec';
import type { WorkflowSpec } from './types';

const spec: WorkflowSpec = {
  ...createSpec('Loop'),
  initial_state: 'a',
  states: [{ id: 'a' }, { id: 'b' }, { id: 'c', terminal: true }],
  events: [{ id: 'go' }, { id: 'back' }, { id: 'stay' }],
  transitions: [
    { id: 'ab', source: 'a', target: 'b', event: 'go' },
    { id: 'ba', source: 'b', target: 'a', event: 'back' },
    { id: 'bc', source: 'b', target: 'c', event: 'go' },
    { id: 'bb', source: 'b', target: 'b', event: 'stay' },
  ],
  layout: {},
};

describe('nodes and edges', () => {
  it('lays out states that have no saved position', () => {
    const nodes = buildNodes(spec);
    assert.deepEqual(nodes.map((n) => n.id), ['a', 'b', 'c']);
    assert.equal(nodes[0].data.initial, true);
    assert.ok(nodes[0].position.y < nodes[1].position.y);
  });

  it('keeps the position a node already has', () => {
    const first = buildNodes(spec);
    first[2] = { ...first[2], position: { x: 999, y: 999 } };
    assert.deepEqual(buildNodes(spec, first)[2].position, { x: 999, y: 999 });
  });

  it('marks the selected edge', () => {
    const edges = buildEdges(spec, 'bc');
    assert.equal(edges.find((e) => e.id === 'bc')?.selected, true);
    assert.equal(edges.find((e) => e.id === 'ab')?.selected, false);
  });

  it('bends opposite transitions apart and leaves single ones straight', () => {
    const offsets = edgeOffsets(spec.transitions);
    assert.equal(offsets.get('bc'), 0);
    const ab = offsets.get('ab') ?? 0;
    const ba = offsets.get('ba') ?? 0;
    assert.notEqual(ab, 0);
    // Same sign relative to their own direction means opposite sides on screen.
    assert.equal(Math.sign(ab), Math.sign(ba));
    assert.equal(offsets.get('bb'), 0);
  });
});

describe('layouts', () => {
  it('tidy layout gives every state a position', () => {
    assert.deepEqual(Object.keys(tidyLayout(spec)).sort(), ['a', 'b', 'c']);
  });

  it('organic layout is deterministic', () => {
    assert.deepEqual(organicLayout(spec), organicLayout(spec));
  });
});

describe('edge geometry', () => {
  const box = { x: 0, y: 0, width: 100, height: 50 };

  it('finds where a line leaves a box', () => {
    assert.deepEqual(borderPoint(box, { x: 500, y: 25 }), { x: 100, y: 25 });
    assert.deepEqual(borderPoint(box, { x: 50, y: -100 }), { x: 50, y: 0 });
  });

  it('connects the facing sides of two states', () => {
    const right = { x: 300, y: 0, width: 100, height: 50 };
    const across = transitionGeometry(box, right, 0);
    assert.equal(across.path, 'M 100 25 C 200 25, 200 25, 300 25');
    assert.equal(across.labelX, 200);
    assert.deepEqual([across.anchorX, across.anchorY], [0, 0]);

    const below = { x: 0, y: 200, width: 100, height: 50 };
    const down = transitionGeometry(box, below, 0);
    assert.ok(down.path.startsWith('M 50 50 C'));
    assert.ok(down.path.endsWith('50 200'));
  });

  it('keeps ports off the rounded corners', () => {
    const farBelow = { x: 400, y: 120, width: 100, height: 50 };
    const geometry = transitionGeometry(box, farBelow, 0);
    const [x, y] = geometry.path.slice(2).split(' ').map(Number);
    assert.equal(x, 100);
    assert.ok(y >= 14 && y <= 36);
  });

  it('puts the labels of opposite transitions on opposite sides', () => {
    const below = { x: 0, y: 200, width: 100, height: 50 };
    const down = transitionGeometry(box, below, 0.5);
    const up = transitionGeometry(below, box, 0.5);
    assert.equal(down.anchorX, -1);
    assert.equal(up.anchorX, 1);
  });
});
