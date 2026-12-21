'use client';

import { ReactFlowProvider } from '@xyflow/react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useFeedback } from '@/components/Feedback';
import { api, ApiError } from '@/lib/api';
import { reloadAt } from '@/lib/session';
import { Canvas, type Selection } from '@/components/Canvas';
import { PreviewBar } from '@/components/PreviewBar';
import { Summary } from '@/components/Summary';
import { Toolbar } from '@/components/Toolbar';
import type { SimulationView } from '@/lib/editorContext';
import { withLayout } from '@/lib/graph';
import { useSimulation, useSpecHistory, useValidation } from '@/lib/hooks';
import { AssistantPanel, type Draft } from '@/panels/AssistantPanel';
import { appliedSpec, diffDraft, previewSpec, type DraftDiff } from '@/lib/diff';
import { ExportPanel } from '@/panels/ExportPanel';
import { Inspector } from '@/panels/Inspector';
import { ProblemsPanel } from '@/panels/ProblemsPanel';
import { SimulatorPanel } from '@/panels/SimulatorPanel';
import { createSpec, toIdentifier, uniqueId } from '@/lib/spec';
import type { SpecSummary, WorkflowSpec } from '@/lib/types';

type Tab = 'inspect' | 'problems' | 'simulate' | 'assistant' | 'export';

const LAST_SPEC_KEY = 'blueprint:last-spec';

export function Editor() {
  const history = useSpecHistory();
  const { spec, load, change, undo, redo } = history;
  const [specs, setSpecs] = useState<SpecSummary[]>([]);
  const [savedJson, setSavedJson] = useState('');
  const [selection, setSelection] = useState<Selection>(null);
  const [tab, setTab] = useState<Tab>('inspect');
  const [canvasKey, setCanvasKey] = useState(0);
  const [draft, setDraft] = useState<Draft | null>(null);
  const report = useValidation(spec);
  const simulation = useSimulation(spec, tab === 'simulate');
  const { reset: resetSimulation, replay } = simulation;
  const dirty = useMemo(() => spec !== null && JSON.stringify(spec) !== savedJson, [spec, savedJson]);

  const { toast, confirm } = useFeedback();
  const flash = useCallback(
    (text: string, tone: 'info' | 'error' = 'info') => toast(text, { tone }),
    [toast],
  );
  // A plan limit (402) comes with a way to lift it.
  const fail = useCallback(
    (error: unknown) =>
      toast((error as Error).message, {
        tone: 'error',
        action:
          error instanceof ApiError && error.status === 402 ? { label: 'See plans', run: () => reloadAt('/app/team/') } : undefined,
      }),
    [toast],
  );

  const show = useCallback(
    (next: WorkflowSpec, saved: boolean) => {
      const laidOut = withLayout(next);
      load(laidOut);
      setSavedJson(saved ? JSON.stringify(laidOut) : '');
      setSelection(null);
      setDraft(null);
      setCanvasKey((key) => key + 1);
      resetSimulation();
    },
    [load, resetSimulation],
  );

  const router = useRouter();
  const params = useSearchParams();

  // Keep the address bar pointing at what is open, so a reload or a shared link reopens it.
  // Next.js reports our own replaceState calls as new search params; remembering the
  // query we wrote lets the loader below tell them apart from real navigation.
  const ownQuery = useRef<string | null>(null);
  const remember = useCallback((id: string | null) => {
    const query = id ? `spec=${encodeURIComponent(id)}` : '';
    ownQuery.current = query;
    window.history.replaceState(null, '', query ? `/app/editor/?${query}` : '/app/editor/');
  }, []);

  const open = useCallback(
    async (id: string) => {
      try {
        show(await api.getSpec(id), true);
        localStorage.setItem(LAST_SPEC_KEY, id);
        remember(id);
      } catch (error) {
        fail(error);
      }
    },
    [show, fail, remember],
  );

  const query = params.toString();

  useEffect(() => {
    if (query === ownQuery.current) return;
    const search = new URLSearchParams(query);
    const specParam = search.get('spec');
    const templateParam = search.get('template');
    const newParam = search.get('new');
    // The URL can change while a request is in flight (the first render may not see its
    // query yet), so a stale run must never overwrite what a newer one opened.
    let cancelled = false;
    const start = async () => {
      let list: SpecSummary[] = [];
      try {
        list = await api.listSpecs();
        if (cancelled) return;
        setSpecs(list);
      } catch {
        if (cancelled) return;
        flash('Cannot reach the Blueprint API. Start it with `blueprint serve`.', 'error');
      }
      const taken = list.map((s) => s.id);
      if (templateParam) {
        try {
          const template = await api.getTemplate(templateParam);
          if (cancelled) return;
          show({ ...template, id: uniqueId(toIdentifier(template.id, 'workflow'), taken) }, false);
          remember(null);
          flash(`Started from the ${template.name} template. Save to keep it.`);
          return;
        } catch (error) {
          if (cancelled) return;
          fail(error);
        }
      }
      if (newParam) {
        show(createSpec('New workflow', taken), false);
        remember(null);
        return;
      }
      const readable = list.filter((s) => s.readable);
      const wanted = specParam ?? localStorage.getItem(LAST_SPEC_KEY);
      const first = readable.find((s) => s.id === wanted) ?? readable[0];
      if (!first) {
        show(createSpec('My workflow'), false);
        return;
      }
      try {
        const spec = await api.getSpec(first.id);
        if (cancelled) return;
        show(spec, true);
        localStorage.setItem(LAST_SPEC_KEY, first.id);
        remember(first.id);
      } catch (error) {
        if (!cancelled) fail(error);
      }
    };
    void start();
    return () => {
      cancelled = true;
    };
  }, [show, flash, fail, remember, query]);

  const confirmDiscard = async () =>
    !dirty ||
    (await confirm({
      title: 'Discard unsaved changes?',
      body: 'Your edits to this workflow have not been saved.',
      confirm: 'Discard changes',
      danger: true,
    }));

  const save = useCallback(async () => {
    if (!spec || !dirty) return;
    try {
      await api.saveSpec(spec);
      setSavedJson(JSON.stringify(spec));
      setSpecs(await api.listSpecs());
      localStorage.setItem(LAST_SPEC_KEY, spec.id);
      remember(spec.id);
      flash(`Saved ${spec.id}.json`);
    } catch (error) {
      fail(error);
    }
  }, [spec, dirty, flash, fail, remember]);

  const remove = async () => {
    if (!spec) return;
    const ok = await confirm({
      title: `Delete ${spec.name || spec.id}?`,
      body: `${spec.id}.json will be removed from the workspace. You can undo this right after.`,
      confirm: 'Delete workflow',
      danger: true,
    });
    if (!ok) return;
    const deleted = spec;
    try {
      await api.deleteSpec(deleted.id);
      if (localStorage.getItem(LAST_SPEC_KEY) === deleted.id) localStorage.removeItem(LAST_SPEC_KEY);
      setSavedJson(JSON.stringify(deleted)); // nothing left to lose, so leaving does not warn
      router.push('/app/');
      toast(`Deleted ${deleted.name || deleted.id}`, {
        action: {
          label: 'Undo',
          run: () =>
            void api
              .saveSpec(deleted)
              .then(() => router.push(`/app/editor/?spec=${encodeURIComponent(deleted.id)}`))
              .catch(fail),
        },
      });
    } catch (error) {
      fail(error);
    }
  };

  const createNew = async () => {
    if (!(await confirmDiscard())) return;
    show(createSpec('New workflow', specs.map((s) => s.id)), false);
    remember(null);
    setTab('inspect');
    flash('Name the workflow, add states, then save.');
  };

  // Keyboard shortcuts, except while typing in a field (where the browser's own undo applies).
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const typing = (event.target as HTMLElement).closest('input, textarea, select');
      const mod = event.metaKey || event.ctrlKey;
      if (mod && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void save();
      } else if (mod && !typing && event.key.toLowerCase() === 'z') {
        event.preventDefault();
        if (event.shiftKey) redo();
        else undo();
      } else if (mod && !typing && event.key.toLowerCase() === 'y') {
        event.preventDefault();
        redo();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [save, undo, redo]);

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (dirty) event.preventDefault();
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  const select = useCallback((next: Selection) => {
    setSelection(next);
    if (next) setTab((current) => (current === 'problems' || current === 'export' ? 'inspect' : current));
  }, []);

  const simulationView = useMemo<SimulationView | null>(() => {
    const result = simulation.result;
    if (!result || result.status === 'invalid') return null;
    const accepted = result.steps.filter((step) => step.accepted);
    return {
      current: result.final_state,
      visited: new Set([result.initial_state, ...accepted.map((step) => step.target ?? '')]),
      taken: new Set(accepted.map((step) => step.transition ?? '')),
      last: accepted.at(-1)?.transition ?? null,
    };
  }, [simulation.result]);

  const problems = report ? report.errors + report.warnings : 0;
  const tabs: { id: Tab; label: string }[] = [
    { id: 'inspect', label: 'Inspect' },
    { id: 'problems', label: 'Problems' },
    { id: 'simulate', label: 'Simulate' },
    { id: 'assistant', label: 'Assistant' },
    { id: 'export', label: 'Export' },
  ];

  // An assistant draft is shown on the canvas, read-only, until it is applied or discarded.
  const shown = useMemo(() => (draft ? previewSpec(draft.base, draft.spec) : spec), [draft, spec]);
  const draftDiff = useMemo<DraftDiff | null>(() => {
    if (!draft) return null;
    if (draft.base) return diffDraft(draft.base, draft.spec);
    return { states: new Map(), transitions: new Map(), counts: { added: 0, removed: 0, changed: 0 } };
  }, [draft]);
  const previewDraft = useCallback((next: Draft) => {
    setDraft(next);
    setSelection(null);
    setCanvasKey((key) => key + 1);
  }, []);
  const applyDraft = () => {
    if (!draft) return;
    change(appliedSpec(draft.base ?? spec, draft.spec));
    setDraft(null);
    setCanvasKey((key) => key + 1);
    flash('Draft applied. Review it, then save.');
  };
  const discardDraft = () => {
    setDraft(null);
    setCanvasKey((key) => key + 1);
  };

  // The sliding underline follows the active tab (and its width, which changes with the problem count).
  const tabsRef = useRef<HTMLElement>(null);
  const [indicator, setIndicator] = useState<{ width: number; transform: string }>({ width: 0, transform: 'none' });
  useLayoutEffect(() => {
    const button = tabsRef.current?.querySelector<HTMLElement>(`[data-tab="${tab}"]`);
    if (button) setIndicator({ width: button.offsetWidth, transform: `translateX(${button.offsetLeft}px)` });
  }, [tab, problems]);

  return (
    <div className="app">
      <Toolbar
        specs={specs}
        currentId={spec?.id ?? null}
        dirty={dirty}
        canUndo={history.canUndo}
        canRedo={history.canRedo}
        onOpen={(id) => void confirmDiscard().then((ok) => (ok ? open(id) : undefined))}
        onNew={() => void createNew()}
        onSave={() => void save()}
        onDelete={() => void remove()}
        onUndo={undo}
        onRedo={redo}
      />
      <main className="workspace">
        {spec && shown ? (
          <ReactFlowProvider key={canvasKey}>
            <Canvas
              spec={shown}
              issues={draft ? [] : (report?.issues ?? [])}
              simulation={tab === 'simulate' && !draft ? simulationView : null}
              selection={draft ? null : selection}
              onSelect={select}
              onChange={change}
              diff={draftDiff}
            >
              {draft && draftDiff && (
                <PreviewBar draft={draft} diff={draftDiff} onApply={applyDraft} onDiscard={discardDraft} />
              )}
              <Summary
                spec={shown}
                report={draft ? draft.result.report : report}
                dirty={dirty}
                onShowProblems={() => setTab('problems')}
              />
            </Canvas>
          </ReactFlowProvider>
        ) : (
          <div className="canvas" />
        )}

        <aside className="sidebar" aria-label="Details">
          <nav className="tabs" role="tablist" ref={tabsRef}>
            {tabs.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                role="tab"
                data-tab={id}
                aria-selected={tab === id}
                className={tab === id ? 'is-active' : undefined}
                onClick={() => {
                  // The simulator paints the canvas; a lingering selection would compete with it.
                  if (id === 'simulate') setSelection(null);
                  setTab(id);
                }}
              >
                {label}
                {id === 'problems' && problems > 0 && (
                  <span className={`tab-count${report?.errors ? '' : ' is-warning'}`}>{problems}</span>
                )}
              </button>
            ))}
            <span className="tab-indicator" style={indicator} aria-hidden="true" />
          </nav>
          <div className="panel" role="tabpanel">
            <div className="panel-body" key={tab}>
            {spec && tab === 'inspect' && (
              <Inspector
                spec={spec}
                selection={selection}
                issues={report?.issues ?? []}
                onChange={change}
                onSelect={select}
              />
            )}
            {spec && tab === 'problems' && (
              <ProblemsPanel
                spec={spec}
                report={report}
                onSelect={(next) => {
                  setSelection(next);
                  setTab('inspect');
                }}
              />
            )}
            {spec && tab === 'simulate' && <SimulatorPanel spec={spec} simulation={simulation} />}
            {spec && tab === 'assistant' && (
              <AssistantPanel
                spec={spec}
                draft={draft}
                onPreview={previewDraft}
                onApply={applyDraft}
                onDiscard={discardDraft}
              />
            )}
            {spec && tab === 'export' && (
              <ExportPanel
                spec={spec}
                onReplay={(events) => {
                  replay(events);
                  setTab('simulate');
                }}
              />
            )}
            </div>
          </div>
        </aside>
      </main>
    </div>
  );
}
