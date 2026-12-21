import assert from 'node:assert/strict';
import { test } from 'node:test';
import { appliedSpec, canonical, diffDraft, previewSpec } from './diff';
import { createSpec } from './spec';
import type { WorkflowSpec } from './types';

function base(): WorkflowSpec {
  const spec = createSpec('Door');
  return {
    ...spec,
    states: [{ id: 'start', name: 'Start' }, { id: 'open' }, { id: 'jammed' }],
    events: [{ id: 'push' }, { id: 'kick' }],
    transitions: [
      { id: 'push_open', source: 'start', target: 'open', event: 'push' },
      { id: 'kick_jam', source: 'start', target: 'jammed', event: 'kick' },
    ],
    layout: { start: { x: 0, y: 0 }, open: { x: 0, y: 150 }, jammed: { x: 300, y: 150 } },
  };
}

function draft(): WorkflowSpec {
  const spec = base();
  return {
    ...spec,
    states: [{ id: 'start', name: 'Closed' }, { id: 'open' }, { id: 'locked', terminal: true }],
    transitions: [
      { id: 'push_open', source: 'start', target: 'open', event: 'push' },
      { id: 'lock', source: 'start', target: 'locked', event: 'kick' },
    ],
    layout: {},
  };
}

test('diffDraft classifies states and transitions', () => {
  const diff = diffDraft(base(), draft());
  assert.equal(diff.states.get('start'), 'changed');
  assert.equal(diff.states.get('open'), undefined);
  assert.equal(diff.states.get('locked'), 'added');
  assert.equal(diff.states.get('jammed'), 'removed');
  assert.equal(diff.transitions.get('lock'), 'added');
  assert.equal(diff.transitions.get('kick_jam'), 'removed');
  assert.deepEqual(diff.counts, { added: 2, removed: 2, changed: 1 });
});

test('previewSpec keeps removed elements as ghosts and existing positions', () => {
  const preview = previewSpec(base(), draft());
  assert.deepEqual(
    preview.states.map((s) => s.id),
    ['start', 'open', 'locked', 'jammed'],
  );
  assert.ok(preview.transitions.some((t) => t.id === 'kick_jam'));
  assert.deepEqual(preview.layout?.open, { x: 0, y: 150 });
  assert.ok(preview.layout?.locked, 'new states get a position');
});

test('appliedSpec drops ghosts and stale positions', () => {
  const applied = appliedSpec(base(), draft());
  assert.equal(applied.states.length, 3);
  assert.equal(applied.layout?.jammed, undefined);
  assert.deepEqual(applied.layout?.start, { x: 0, y: 0 });
  assert.ok(applied.layout?.locked);
});

test('previewSpec without a base just lays the draft out', () => {
  const preview = previewSpec(null, draft());
  assert.equal(preview.states.length, 3);
  assert.ok(preview.states.every((s) => preview.layout?.[s.id]));
});

test('canonical ignores key order and empty values', () => {
  assert.equal(
    canonical({ id: 'a', guard: null, description: '', terminal: false, tags: [] }),
    canonical({ id: 'a' }),
  );
  assert.equal(canonical({ b: 1, a: 2 }), canonical({ a: 2, b: 1 }));
  assert.notEqual(canonical({ id: 'a', guard: 'x > 1' }), canonical({ id: 'a' }));
});
