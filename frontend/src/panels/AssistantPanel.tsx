import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { AssistantStatus, GenerationResult, WorkflowSpec } from '@/lib/types';

interface AssistantPanelProps {
  spec: WorkflowSpec;
  onApply: (spec: WorkflowSpec) => void;
}

/** Describe a workflow in prose; a language model drafts it and the engine checks it. */
export function AssistantPanel({ spec, onApply }: AssistantPanelProps) {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [requirements, setRequirements] = useState('');
  const [refine, setRefine] = useState(spec.states.length > 1);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<GenerationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.assistantStatus().then(setStatus).catch(() => setStatus({ enabled: false, model: null }));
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
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.generate(requirements, refine ? spec : null));
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="assistant">
      <p className="muted">
        Using <code>{status.model}</code>. Drafts are checked by the validator and repaired automatically. Nothing changes until you
        apply a draft.
      </p>
      <div className="field">
        <label htmlFor="requirements">{refine ? 'What should change?' : 'Describe the workflow'}</label>
        <textarea
          id="requirements"
          rows={7}
          value={requirements}
          onChange={(event) => setRequirements(event.target.value)}
          placeholder="Orders are paid, shipped and delivered. Customers can ask for a refund within 30 days…"
        />
      </div>
      <label className="checkbox">
        <input type="checkbox" checked={refine} onChange={(event) => setRefine(event.target.checked)} />
        Refine the current specification instead of starting over
      </label>
      <div className="button-row">
        <button type="button" className="is-primary" disabled={busy || !requirements.trim()} onClick={generate}>
          {busy ? 'Drafting and checking…' : 'Draft specification'}
        </button>
      </div>
      {error && <p className="notice is-error">{error}</p>}
      {result && (
        <div className="draft">
          <h3>Draft from {result.model}</h3>
          <ol className="attempts">
            {result.attempts.map((attempt) => (
              <li key={attempt.number}>
                Attempt {attempt.number}:{' '}
                {attempt.errors || attempt.warnings
                  ? `${attempt.errors} errors, ${attempt.warnings} warnings`
                  : 'passed every check'}
              </li>
            ))}
          </ol>
          {result.diff_summary && <p>Changes: {result.diff_summary}</p>}
          {result.spec ? (
            <div className="button-row">
              <button
                type="button"
                className="is-primary"
                onClick={() => {
                  onApply(result.spec!);
                  setResult(null);
                }}
              >
                Apply draft
              </button>
              <button type="button" onClick={() => setResult(null)}>
                Discard
              </button>
            </div>
          ) : (
            <p className="notice is-error">The model did not produce a usable specification. Try rephrasing the description.</p>
          )}
        </div>
      )}
    </div>
  );
}
