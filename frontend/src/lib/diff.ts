// What an assistant draft changes, element by element, and a combined spec that
// shows the draft with the removed parts of the original still drawn as ghosts.
import { withLayout } from './graph';
import type { WorkflowSpec } from './types';

export type Change = 'added' | 'removed' | 'changed';

export interface DraftDiff {
  states: Map<string, Change>;
  transitions: Map<string, Change>;
  /** Counts for the banner, such as { added: 2, removed: 1, changed: 3 }. */
  counts: Record<Change, number>;
}

/** A stable text form that ignores key order and empty values (null, '', false, []),
 *  which the server and the editor do not always write the same way. */
export function canonical(value: unknown): string {
  const clean = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.map(clean);
    if (v && typeof v === 'object') {
      return Object.fromEntries(
        Object.entries(v)
          .filter(([, x]) => x !== null && x !== undefined && x !== '' && x !== false && !(Array.isArray(x) && x.length === 0))
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([k, x]) => [k, clean(x)]),
      );
    }
    return v;
  };
  return JSON.stringify(clean(value));
}

function compare<T extends { id: string }>(before: T[], after: T[]): Map<string, Change> {
  const old = new Map(before.map((item) => [item.id, item]));
  const changes = new Map<string, Change>();
  for (const item of after) {
    const previous = old.get(item.id);
    if (!previous) changes.set(item.id, 'added');
    else if (canonical(previous) !== canonical(item)) changes.set(item.id, 'changed');
  }
  const kept = new Set(after.map((item) => item.id));
  for (const item of before) if (!kept.has(item.id)) changes.set(item.id, 'removed');
  return changes;
}

export function diffDraft(base: WorkflowSpec, draft: WorkflowSpec): DraftDiff {
  const states = compare(base.states, draft.states);
  const transitions = compare(base.transitions, draft.transitions);
  const counts: Record<Change, number> = { added: 0, removed: 0, changed: 0 };
  for (const change of [...states.values(), ...transitions.values()]) counts[change] += 1;
  return { states, transitions, counts };
}

/** The draft, laid out where the original was, plus removed states and transitions. */
export function previewSpec(base: WorkflowSpec | null, draft: WorkflowSpec): WorkflowSpec {
  if (!base) return withLayout(draft);
  // Keep existing states where the person put them; only new ones get a position.
  const layout = { ...(draft.layout ?? {}), ...(base.layout ?? {}) };
  const kept = new Set(draft.states.map((s) => s.id));
  const removedStates = base.states.filter((s) => !kept.has(s.id));
  const allStates = new Set([...kept, ...removedStates.map((s) => s.id)]);
  const keptTransitions = new Set(draft.transitions.map((t) => t.id));
  const removedTransitions = base.transitions.filter(
    (t) => !keptTransitions.has(t.id) && allStates.has(t.source) && allStates.has(t.target),
  );
  return withLayout({
    ...draft,
    states: [...draft.states, ...removedStates],
    transitions: [...draft.transitions, ...removedTransitions],
    layout,
  });
}

/** The draft as it will be applied: positions kept for existing states, new ones placed. */
export function appliedSpec(base: WorkflowSpec | null, draft: WorkflowSpec): WorkflowSpec {
  const keep = new Set(draft.states.map((s) => s.id));
  const layout = Object.fromEntries(
    Object.entries({ ...(draft.layout ?? {}), ...(base?.layout ?? {}) }).filter(([id]) => keep.has(id)),
  );
  return withLayout({ ...draft, layout });
}
