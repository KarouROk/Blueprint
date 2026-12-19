// Pure helpers that return an updated copy of a specification.
// Keeping edits immutable makes undo/redo a simple stack of snapshots.
import type { Position, Rule, State, Transition, WorkflowSpec } from './types';

type Collection = 'states' | 'events' | 'transitions' | 'actors' | 'variables' | 'rules';

/** Turn free text into a snake_case identifier, e.g. "Refund requested" -> "refund_requested". */
export function toIdentifier(text: string, fallback = 'item'): string {
  const id = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 64);
  if (!id) return fallback;
  return /^[a-z]/.test(id) ? id : `${fallback}_${id}`.slice(0, 64);
}

/** Return `base`, or `base_2`, `base_3`... whichever is not taken yet. */
export function uniqueId(base: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  if (!used.has(base)) return base;
  let n = 2;
  while (used.has(`${base}_${n}`)) n += 1;
  return `${base}_${n}`;
}

export function createSpec(name: string, takenIds: Iterable<string> = []): WorkflowSpec {
  return {
    id: uniqueId(toIdentifier(name, 'workflow'), takenIds),
    name,
    version: '0.1.0',
    description: '',
    initial_state: 'start',
    states: [{ id: 'start', name: 'Start' }],
    events: [],
    transitions: [],
    actors: [],
    variables: [],
    rules: [],
    layout: { start: { x: 0, y: 0 } },
  };
}

export function displayName(item: { id: string; name?: string | null }): string {
  return item.name?.trim() || item.id.replace(/_/g, ' ');
}

// --------------------------------------------------------------------------
// States
// --------------------------------------------------------------------------

export function addState(spec: WorkflowSpec, position: Position): [WorkflowSpec, string] {
  const id = uniqueId('state', spec.states.map((s) => s.id));
  const state: State = { id, name: `New state` };
  return [
    { ...spec, states: [...spec.states, state], layout: { ...spec.layout, [id]: position } },
    id,
  ];
}

/** Update a state; renaming its id rewires every reference to it. */
export function updateState(spec: WorkflowSpec, id: string, patch: Partial<State>): WorkflowSpec {
  const newId = patch.id ?? id;
  const rename = (value: string) => (value === id ? newId : value);
  const layout = { ...spec.layout };
  if (newId !== id && layout[id]) {
    layout[newId] = layout[id];
    delete layout[id];
  }
  return {
    ...spec,
    initial_state: rename(spec.initial_state),
    states: spec.states.map((s) => (s.id === id ? { ...s, ...patch } : s)),
    transitions: spec.transitions.map((t) => ({
      ...t,
      source: rename(t.source),
      target: rename(t.target),
    })),
    rules: spec.rules.map((r) => ({ ...r, states: r.states?.map(rename) })),
    layout,
  };
}

export function removeState(spec: WorkflowSpec, id: string): WorkflowSpec {
  const states = spec.states.filter((s) => s.id !== id);
  if (states.length === 0) return spec; // a spec always keeps at least one state
  const layout = { ...spec.layout };
  delete layout[id];
  return {
    ...spec,
    states,
    initial_state: spec.initial_state === id ? states[0].id : spec.initial_state,
    transitions: spec.transitions.filter((t) => t.source !== id && t.target !== id),
    rules: spec.rules.map((r) => ({ ...r, states: r.states?.filter((s) => s !== id) })),
    layout,
  };
}

export function moveStates(spec: WorkflowSpec, positions: Record<string, Position>): WorkflowSpec {
  return { ...spec, layout: { ...spec.layout, ...positions } };
}

// --------------------------------------------------------------------------
// Transitions and events
// --------------------------------------------------------------------------

export function addTransition(
  spec: WorkflowSpec,
  source: string,
  target: string,
): [WorkflowSpec, string] {
  const event = uniqueId('new_event', spec.events.map((e) => e.id));
  const id = uniqueId(`${source}_to_${target}`, spec.transitions.map((t) => t.id));
  const transition: Transition = { id, source, target, event };
  return [
    {
      ...spec,
      events: [...spec.events, { id: event }],
      transitions: [...spec.transitions, transition],
    },
    id,
  ];
}

/** Update a transition, declaring its event if the name is new. */
export function updateTransition(
  spec: WorkflowSpec,
  id: string,
  patch: Partial<Transition>,
): WorkflowSpec {
  const events =
    patch.event && !spec.events.some((e) => e.id === patch.event)
      ? [...spec.events, { id: patch.event }]
      : spec.events;
  return {
    ...spec,
    events,
    transitions: spec.transitions.map((t) => (t.id === id ? { ...t, ...patch } : t)),
  };
}

export function removeTransition(spec: WorkflowSpec, id: string): WorkflowSpec {
  return { ...spec, transitions: spec.transitions.filter((t) => t.id !== id) };
}

/** Rename an event everywhere it is used. */
export function renameEvent(spec: WorkflowSpec, id: string, newId: string): WorkflowSpec {
  return {
    ...spec,
    events: spec.events.map((e) => (e.id === id ? { ...e, id: newId } : e)),
    transitions: spec.transitions.map((t) => (t.event === id ? { ...t, event: newId } : t)),
  };
}

/** Rename an actor everywhere it is used. */
export function renameActor(spec: WorkflowSpec, id: string, newId: string): WorkflowSpec {
  return {
    ...spec,
    actors: spec.actors.map((a) => (a.id === id ? { ...a, id: newId } : a)),
    transitions: spec.transitions.map((t) => (t.actor === id ? { ...t, actor: newId } : t)),
  };
}

// --------------------------------------------------------------------------
// Generic list editing for events, actors, variables and rules
// --------------------------------------------------------------------------

export function updateItem<K extends Collection>(
  spec: WorkflowSpec,
  collection: K,
  index: number,
  patch: Partial<WorkflowSpec[K][number]>,
): WorkflowSpec {
  const items = spec[collection].map((item, i) => (i === index ? { ...item, ...patch } : item));
  return { ...spec, [collection]: items };
}

export function removeItem(spec: WorkflowSpec, collection: Collection, index: number) {
  return { ...spec, [collection]: spec[collection].filter((_, i) => i !== index) };
}

export function addRule(spec: WorkflowSpec): WorkflowSpec {
  const rule: Rule = {
    id: uniqueId('rule', spec.rules.map((r) => r.id)),
    condition: 'true',
    states: [],
  };
  return { ...spec, rules: [...spec.rules, rule] };
}
