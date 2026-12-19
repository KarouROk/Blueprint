import type { useSimulation } from '@/lib/hooks';
import { displayName } from '@/lib/spec';
import type { WorkflowSpec } from '@/lib/types';

interface SimulatorPanelProps {
  spec: WorkflowSpec;
  simulation: ReturnType<typeof useSimulation>;
}

/** Click through the workflow one event at a time; the canvas follows along. */
export function SimulatorPanel({ spec, simulation }: SimulatorPanelProps) {
  const { result, error, steps, context } = simulation;
  if (error) return <p className="notice is-error">{error}</p>;
  if (!result) return <p className="muted">Starting the simulator…</p>;
  if (result.status === 'invalid') {
    return (
      <div className="empty">
        <h2>Fix the errors first</h2>
        <p>The simulator needs a specification without errors. Open the Problems tab to see them.</p>
      </div>
    );
  }

  const current = spec.states.find((s) => s.id === result.final_state);
  return (
    <div className="simulator">
      <div className="sim-current">
        <span className="sim-label">Current state</span>
        <strong>{current ? displayName(current) : result.final_state}</strong>
        {result.finished && <span className="tag">Finished</span>}
      </div>

      {spec.variables.length > 0 && (
        <section className="section">
          <h3>Data sent with the next event</h3>
          <div className="sim-context">
            {spec.variables.map((variable) => (
              <label key={variable.id} className="sim-variable">
                <span>{variable.id}</span>
                {variable.type === 'boolean' ? (
                  <input
                    type="checkbox"
                    checked={Boolean(context[variable.id])}
                    onChange={(event) => simulation.setValue(variable.id, event.target.checked)}
                  />
                ) : (
                  <input
                    type={variable.type === 'number' ? 'number' : 'text'}
                    value={String(context[variable.id] ?? '')}
                    onChange={(event) =>
                      simulation.setValue(
                        variable.id,
                        variable.type === 'number' ? Number(event.target.value) : event.target.value,
                      )
                    }
                  />
                )}
              </label>
            ))}
          </div>
        </section>
      )}

      <section className="section">
        <h3>What can happen next</h3>
        {result.available.length === 0 ? (
          <p className="muted">{result.finished ? 'The workflow has ended.' : 'Nothing: this state is a dead end.'}</p>
        ) : (
          <div className="event-buttons">
            {result.available.map((option) => (
              <button
                key={option.transition}
                type="button"
                className={option.enabled ? 'is-enabled' : 'is-blocked'}
                onClick={() => simulation.fire(option.event)}
                title={option.guard ? `Requires ${option.guard}` : undefined}
              >
                <span className="event-name">{option.event}</span>
                <span className="event-target">to {option.target}</span>
                {option.guard && <span className={`event-guard${option.enabled ? '' : ' is-blocked'}`}>[{option.guard}]</span>}
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="section">
        <header className="section-header">
          <h3>Steps</h3>
          <div className="button-row">
            <button type="button" disabled={!steps.length} onClick={simulation.back}>
              Undo step
            </button>
            <button type="button" disabled={!steps.length} onClick={simulation.reset}>
              Restart
            </button>
          </div>
        </header>
        <ol className="sim-steps">
          <li className="sim-step">
            Started in <strong>{result.initial_state}</strong>
          </li>
          {result.steps.map((step) => (
            <li key={step.index} className={`sim-step${step.accepted ? '' : ' is-rejected'}`}>
              <span className="event-name">{step.event}</span>{' '}
              {step.accepted ? (
                <>
                  moved to <strong>{step.target}</strong>
                </>
              ) : (
                <span>was rejected: {step.reason}</span>
              )}
              {step.violations.map((violation) => (
                <div key={violation.rule} className="notice is-warning">
                  {violation.message}
                </div>
              ))}
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
