// Read-only view state shared with the canvas nodes and edges, so they can show
// problems, simulation progress and hover highlighting without prop drilling.
import { createContext, useContext } from 'react';
import type { DraftDiff } from './diff';
import type { Issue, Severity } from './types';

export interface SimulationView {
  current: string;
  visited: Set<string>;
  taken: Set<string>;
  last: string | null;
}

export interface FocusView {
  states: Set<string>;
  transitions: Set<string>;
}

export interface EditorView {
  issues: Map<string, Issue[]>;
  simulation: SimulationView | null;
  focus: FocusView | null;
  /** Set while an assistant draft is previewed on the canvas. */
  diff: DraftDiff | null;
  selectTransition: (id: string) => void;
}

export const EditorContext = createContext<EditorView>({
  issues: new Map(),
  simulation: null,
  focus: null,
  diff: null,
  selectTransition: () => {},
});

export const useEditorView = () => useContext(EditorContext);

const RANK: Record<Severity, number> = { error: 0, warning: 1, info: 2 };

/** The most serious severity in a list of issues, ignoring notes. */
export function worstSeverity(issues: Issue[]): 'error' | 'warning' | null {
  const worst = [...issues].sort((a, b) => RANK[a.severity] - RANK[b.severity])[0];
  return worst && worst.severity !== 'info' ? worst.severity : null;
}
