import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { plural } from '@/lib/format';
import type { AssistantStatus, GenerationResult, Progress, WorkflowSpec } from '@/lib/types';

export interface Draft {
  spec: WorkflowSpec;
  /** The spec the draft refines, or null for a fresh draft. */
  base: WorkflowSpec | null;
  result: GenerationResult;
}

interface AssistantPanelProps {
  spec: WorkflowSpec;
  draft: Draft | null;
  onPreview: (draft: Draft) => void;
  onApply: () => void;
  onDiscard: () => void;
}

type Step = { key: string; tone: 'running' | 'ok' | 'problem'; text: string };

/** Turn the streamed progress into a short timeline a person can follow. */
function steps(progress: Progress[], model: string): Step[] {
  const out: Step[] = [];
  for (const p of progress) {
    if (p.type === 'drafting') {
      const text =
        p.attempt === 1 ? `Drafting with ${model}` : `Repairing with the validator's feedback (attempt ${p.attempt} of ${p.max_attempts})`;
      out.push({ key: `d${p.attempt}`, tone: 'running', text });
    } else if (p.type === 'checked') {
      const last = out.at(-1);
      if (last?.tone === 'running') last.tone = 'ok';
      const problems = [p.errors && plural(p.errors, 'error'), p.warnings && plural(p.warnings, 'warning')].filter(Boolean);
      out.push({
        key: `c${p.attempt}`,
        tone: problems.length ? 'problem' : 'ok',
        text: problems.length ? `Validator found ${problems.join(' and ')}` : 'Passed every check',
      });
    }
  }
  return out;
}

/** Describe a workflow in prose; a language model drafts it, the engine checks it, and the
 *  draft is previewed on the canvas before anything changes. */
export function AssistantPanel({ spec, draft, onPreview, onApply, onDiscard }: AssistantPanelProps) {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [requirements, setRequirements] = useState('');
  const [refine, setRefine] = useState(spec.states.length > 1);
  const [progress, setProgress] = useState<Progress[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    api.assistantStatus().then(setStatus).catch(() => setStatus({ enabled: false, model: null }));
    return () => abort.current?.abort();
  }, []);

  if (!status) return <p className="muted">Checking the assistant…</p>;
  if (!status.enabled) {
    return (
      <div className="empty">
        <h2>Connect a language model</h2>
        <p>
          The assistant drafts specifications from a description, then Blueprint validates and repairs them. Set{' '}
          <code>BLUEPRINT_LLM_MODEL</code> (plus <code>BLUEPRINT_LLM_BASE_URL</code> and <code>BLUEPRINT_LLM_API_KEY</code> if
          needed) and restart <code>blueprint serve</code>. Any OpenAI-compatible endpoint works, including a local Ollama.
        </p>
      </div>
    );
  }

  const generate = async () => {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    const base = refine ? spec : null;
    setBusy(true);
    setError(null);
    setProgress([]);
    try {
      await api.generateStream(
        requirements,
        base,
        (line) => {
          if (line.type === 'error') setError(line.detail);
          else if (line.type === 'result') {
            if (line.result.spec) onPreview({ spec: line.result.spec, base, result: line.result });
            else setError('The model did not produce a usable specification. Try describing the workflow differently.');
          }
          setProgress((all) => [...all, line]);
        },
        controller.signal,
      );
    } catch (reason) {
      if (!controller.signal.aborted) setError((reason as Error).message);
    } finally {
      if (abort.current === controller) setBusy(false);
    }
  };

  const timeline = steps(progress, status.model ?? 'the model');
  const report = draft?.result.report;

  return (
    <div className="assistant">
      <p className="muted">
        Describe what should happen in plain language. Drafts are checked by the validator and repaired automatically, then shown on the
        canvas. Nothing changes until you apply a draft.
      </p>
      <div className="field">
        <label htmlFor="requirements">{refine ? 'What should change?' : 'Describe the workflow'}</label>
        <textarea
          id="requirements"
          rows={6}
          value={requirements}
          disabled={busy}
          onChange={(event) => setRequirements(event.target.value)}
          onKeyDown={(event) => {
            if ((event.metaKey || event.ctrlKey) && event.key === 'Enter' && requirements.trim() && !busy) void generate();
          }}
          placeholder={
            refine
              ? 'Let support agents escalate refunds over CHF 500 to a manager…'
              : 'Orders are paid, shipped and delivered. Customers can ask for a refund within 30 days…'
          }
        />
      </div>
      <label className="checkbox">
        <input type="checkbox" checked={refine} disabled={busy} onChange={(event) => setRefine(event.target.checked)} />
        Refine the current workflow instead of starting over
      </label>
      <div className="button-row">
        <button type="button" className="is-primary" disabled={busy || !requirements.trim()} onClick={() => void generate()}>
          {busy ? 'Working…' : draft ? 'Draft again' : 'Draft workflow'}
        </button>
        {busy && (
          <button type="button" onClick={() => abort.current?.abort()}>
            Stop
          </button>
        )}
      </div>

      {timeline.length > 0 && (
        <ol className="timeline" aria-live="polite">
          {timeline.map((step) => (
            <li key={step.key} className={`is-${step.tone}`}>
              <span className="timeline-mark" aria-hidden="true" />
              {step.text}
            </li>
          ))}
        </ol>
      )}

      {error && <p className="notice is-error">{error}</p>}

      {draft && !busy && (
        <div className="draft">
          <h3>{draft.base ? 'Proposed changes' : 'New draft'} on the canvas</h3>
          <p className="muted">
            {draft.base ? 'New elements are green, removed ones red and changed ones amber. ' : ''}
            {report && (report.errors || report.warnings)
              ? `The best attempt still has ${[report.errors && plural(report.errors, 'error'), report.warnings && plural(report.warnings, 'warning')]
                  .filter(Boolean)
                  .join(' and ')}; you can fix them after applying.`
              : 'It passes every check.'}
          </p>
          <div className="button-row">
            <button type="button" className="is-primary" onClick={onApply}>
              Apply draft
            </button>
            <button type="button" onClick={onDiscard}>
              Discard
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
