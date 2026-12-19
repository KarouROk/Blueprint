import { useCallback, useEffect, useMemo, useReducer, useState } from 'react';
import { api } from './api';
import type { SimulationResult, Step, ValidationReport, Value, WorkflowSpec } from './types';

// --------------------------------------------------------------------------
// Undo / redo history of specification snapshots
// --------------------------------------------------------------------------

interface History {
  past: WorkflowSpec[];
  present: WorkflowSpec | null;
  future: WorkflowSpec[];
}

type HistoryAction =
  | { type: 'load'; spec: WorkflowSpec }
  | { type: 'change'; spec: WorkflowSpec }
  | { type: 'undo' }
  | { type: 'redo' };

const LIMIT = 100;

function historyReducer(state: History, action: HistoryAction): History {
  switch (action.type) {
    case 'load':
      return { past: [], present: action.spec, future: [] };
    case 'change':
      if (!state.present || action.spec === state.present) return state;
      return { past: [...state.past, state.present].slice(-LIMIT), present: action.spec, future: [] };
    case 'undo': {
      const previous = state.past.at(-1);
      if (!previous || !state.present) return state;
      return { past: state.past.slice(0, -1), present: previous, future: [state.present, ...state.future] };
    }
    case 'redo': {
      const [next, ...rest] = state.future;
      if (!next || !state.present) return state;
      return { past: [...state.past, state.present], present: next, future: rest };
    }
  }
}

export function useSpecHistory() {
  const [history, dispatch] = useReducer(historyReducer, { past: [], present: null, future: [] });
  return {
    spec: history.present,
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
    load: useCallback((spec: WorkflowSpec) => dispatch({ type: 'load', spec }), []),
    change: useCallback((spec: WorkflowSpec) => dispatch({ type: 'change', spec }), []),
    undo: useCallback(() => dispatch({ type: 'undo' }), []),
    redo: useCallback(() => dispatch({ type: 'redo' }), []),
  };
}

// --------------------------------------------------------------------------
// Live validation by the Python engine (debounced)
// --------------------------------------------------------------------------

export function useValidation(spec: WorkflowSpec | null, delay = 250) {
  const [report, setReport] = useState<ValidationReport | null>(null);
  useEffect(() => {
    if (!spec) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api
        .validate(spec, controller.signal)
        .then(setReport)
        .catch((error: unknown) => {
          if (!controller.signal.aborted) console.error(error);
        });
    }, delay);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [spec, delay]);
  return report;
}

// --------------------------------------------------------------------------
// Interactive simulation
// --------------------------------------------------------------------------

export function useSimulation(spec: WorkflowSpec | null, active: boolean) {
  const defaults = useMemo(
    () => Object.fromEntries((spec?.variables ?? []).map((v) => [v.id, v.default ?? initial(v.type)])),
    [spec?.variables],
  );
  const [overrides, setOverrides] = useState<Record<string, Value>>({});
  const [steps, setSteps] = useState<Step[]>([]);
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Only keep values for variables that still exist with the same type.
  const context = useMemo(() => {
    const values: Record<string, Value> = { ...defaults };
    for (const [key, value] of Object.entries(overrides)) {
      if (key in defaults && typeof value === typeof defaults[key]) values[key] = value;
    }
    return values;
  }, [defaults, overrides]);

  useEffect(() => {
    if (!spec || !active) return;
    let cancelled = false;
    api
      .simulate(spec, steps, context)
      .then((value) => {
        if (cancelled) return;
        setResult(value);
        setError(null);
      })
      .catch((reason: Error) => !cancelled && setError(reason.message));
    return () => {
      cancelled = true;
    };
  }, [spec, steps, context, active]);

  return {
    result: active ? result : null,
    error,
    steps,
    context,
    setValue: useCallback((key: string, value: Value) => setOverrides((all) => ({ ...all, [key]: value })), []),
    fire: useCallback((event: string) => setSteps((all) => [...all, { event, data: context }]), [context]),
    replay: useCallback((events: string[]) => setSteps(events.map((event) => ({ event }))), []),
    back: useCallback(() => setSteps((all) => all.slice(0, -1)), []),
    reset: useCallback(() => setSteps([]), []),
  };
}

function initial(type: 'number' | 'boolean' | 'string'): Value {
  return type === 'number' ? 0 : type === 'boolean' ? false : '';
}
