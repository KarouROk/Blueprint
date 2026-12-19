import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  addState,
  addTransition,
  createSpec,
  removeState,
  renameEvent,
  toIdentifier,
  uniqueId,
  updateState,
  updateTransition,
} from './spec';
import type { WorkflowSpec } from './types';

function sample(): WorkflowSpec {
  return {
    ...createSpec('Doors'),
    initial_state: 'closed',
    states: [{ id: 'closed' }, { id: 'open' }, { id: 'locked', terminal: true }],
    events: [{ id: 'push' }, { id: 'lock' }],
    transitions: [
      { id: 'open_door', source: 'closed', target: 'open', event: 'push' },
      { id: 'close_door', source: 'open', target: 'closed', event: 'push' },
      { id: 'lock_door', source: 'closed', target: 'locked', event: 'lock' },
    ],
    rules: [{ id: 'r', condition: 'true', states: ['open', 'locked'] }],
    layout: { closed: { x: 0, y: 0 }, open: { x: 200, y: 0 } },
  };
}

describe('identifiers', () => {
  it('turns text into snake_case ids', () => {
    assert.equal(toIdentifier('Refund requested!'), 'refund_requested');
    assert.equal(toIdentifier('  '), 'item');
    assert.equal(toIdentifier('3D print', 'state'), 'state_3d_print');
  });

  it('finds a free id', () => {
    assert.equal(uniqueId('state', ['state', 'state_2']), 'state_3');
    assert.equal(uniqueId('fresh', ['state']), 'fresh');
  });
});

describe('state edits', () => {
  it('adds a state at a position', () => {
    const [spec, id] = addState(sample(), { x: 5, y: 6 });
    assert.equal(id, 'state');
    assert.deepEqual(spec.layout?.state, { x: 5, y: 6 });
  });

  it('renaming a state rewires every reference', () => {
    const spec = updateState(sample(), 'closed', { id: 'shut' });
    assert.equal(spec.initial_state, 'shut');
    assert.deepEqual(spec.transitions.map((t) => [t.source, t.target]), [
      ['shut', 'open'],
      ['open', 'shut'],
      ['shut', 'locked'],
    ]);
    assert.deepEqual(spec.layout?.shut, { x: 0, y: 0 });
    assert.equal(spec.layout?.closed, undefined);
  });

  it('removing a state removes its transitions and rule references', () => {
    const spec = removeState(sample(), 'open');
    assert.deepEqual(spec.transitions.map((t) => t.id), ['lock_door']);
    assert.deepEqual(spec.rules[0].states, ['locked']);
  });

  it('removing the initial state picks another one', () => {
    assert.equal(removeState(sample(), 'closed').initial_state, 'open');
  });

  it('never removes the last state', () => {
    const single = { ...createSpec('One') };
    assert.equal(removeState(single, 'start'), single);
  });
});

describe('transition edits', () => {
  it('adds a transition with a new event', () => {
    const [spec, id] = addTransition(sample(), 'open', 'locked');
    assert.equal(id, 'open_to_locked');
    assert.ok(spec.events.map((e) => e.id).includes('new_event'));
  });

  it('declares unknown events when a transition uses them', () => {
    const spec = updateTransition(sample(), 'lock_door', { event: 'bolt' });
    assert.deepEqual(spec.events.map((e) => e.id), ['push', 'lock', 'bolt']);
  });

  it('renames events everywhere', () => {
    const spec = renameEvent(sample(), 'push', 'swing');
    assert.equal(spec.transitions.filter((t) => t.event === 'swing').length, 2);
  });
});
