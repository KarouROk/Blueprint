import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { ScenarioSuite, WorkflowSpec } from '@/lib/types';

interface ExportPanelProps {
  spec: WorkflowSpec;
  onReplay: (events: string[]) => void;
}

/** Test scenarios, a Mermaid diagram and the raw JSON, ready to copy. */
export function ExportPanel({ spec, onReplay }: ExportPanelProps) {
  const [suite, setSuite] = useState<ScenarioSuite | null>(null);
  const [mermaid, setMermaid] = useState('');
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.scenarios(spec), api.mermaid(spec)])
      .then(([scenarios, diagram]) => {
        if (cancelled) return;
        setSuite(scenarios);
        setMermaid(diagram);
      })
      .catch(() => !cancelled && setSuite(null));
    return () => {
      cancelled = true;
    };
  }, [spec]);

  const copy = async (label: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(label);
    window.setTimeout(() => setCopied(null), 1500);
  };

  const json = JSON.stringify(spec, null, 2);
  const download = () => {
    const url = URL.createObjectURL(new Blob([json], { type: 'application/json' }));
    const link = Object.assign(document.createElement('a'), { href: url, download: `${spec.id}.json` });
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="export">
      <section className="section">
        <header className="section-header">
          <h3>Test scenarios</h3>
          {suite && (
            <button type="button" onClick={() => copy('scenarios', JSON.stringify(suite.scenarios, null, 2))}>
              {copied === 'scenarios' ? 'Copied' : 'Copy JSON'}
            </button>
          )}
        </header>
        {suite ? (
          <>
            <p className="muted">
              {suite.covered} of {suite.total} transitions covered by {suite.scenarios.length} scenarios.
              {suite.uncovered.length > 0 && ` Unreachable: ${suite.uncovered.join(', ')}.`}
            </p>
            <ol className="scenarios">
              {suite.scenarios.map((scenario) => (
                <li key={scenario.name}>
                  <div className="scenario-path">{scenario.steps.map((step) => step.event).join(', ')}</div>
                  <div className="scenario-meta">
                    ends in <strong>{scenario.final_state}</strong>
                    <button type="button" className="link" onClick={() => onReplay(scenario.steps.map((step) => step.event))}>
                      Replay in simulator
                    </button>
                  </div>
                </li>
              ))}
            </ol>
          </>
        ) : (
          <p className="muted">Scenarios appear once the specification is free of errors.</p>
        )}
      </section>

      <section className="section">
        <header className="section-header">
          <h3>Mermaid diagram</h3>
          <button type="button" onClick={() => copy('mermaid', mermaid)} disabled={!mermaid}>
            {copied === 'mermaid' ? 'Copied' : 'Copy'}
          </button>
        </header>
        <p className="muted">Paste into a README or pull request; GitHub renders it as a diagram.</p>
        <pre className="code-block">{mermaid}</pre>
      </section>

      <section className="section">
        <header className="section-header">
          <h3>Specification JSON</h3>
          <div className="button-row">
            <button type="button" onClick={() => copy('json', json)}>
              {copied === 'json' ? 'Copied' : 'Copy'}
            </button>
            <button type="button" onClick={download}>
              Download
            </button>
          </div>
        </header>
        <pre className="code-block">{json}</pre>
      </section>
    </div>
  );
}
