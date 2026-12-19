import type { Selection } from '@/components/Canvas';
import type { Issue, Severity, ValidationReport, WorkflowSpec } from '@/lib/types';

const GROUPS: { severity: Severity; title: string }[] = [
  { severity: 'error', title: 'Errors' },
  { severity: 'warning', title: 'Warnings' },
  { severity: 'info', title: 'Notes' },
];

/** UNKNOWN_EVENT -> "Unknown event". */
function readable(code: string): string {
  const words = code.toLowerCase().replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

interface ProblemsPanelProps {
  spec: WorkflowSpec;
  report: ValidationReport | null;
  onSelect: (selection: Selection) => void;
}

/** Every issue found by the validation engine, linked to the element it concerns. */
export function ProblemsPanel({ spec, report, onSelect }: ProblemsPanelProps) {
  if (!report) return <p className="muted">Checking the specification…</p>;
  if (report.issues.length === 0) {
    return (
      <div className="empty">
        <h2>No problems found</h2>
        <p>Every state is reachable, every transition is valid and every guard type-checks.</p>
      </div>
    );
  }

  const selectionFor = (issue: Issue): Selection => {
    if (!issue.element) return null;
    if (spec.states.some((s) => s.id === issue.element)) return { kind: 'state', id: issue.element };
    if (spec.transitions.some((t) => t.id === issue.element)) return { kind: 'transition', id: issue.element };
    return null;
  };

  return (
    <div className="problems">
      {GROUPS.map(({ severity, title }) => {
        const issues = report.issues.filter((issue) => issue.severity === severity);
        if (!issues.length) return null;
        return (
          <section key={severity}>
            <h3>
              {title} <span className="count">{issues.length}</span>
            </h3>
            <ul>
              {issues.map((issue, index) => {
                const target = selectionFor(issue);
                return (
                  <li key={index} className={`problem is-${severity}`}>
                    <button type="button" disabled={!target} onClick={() => onSelect(target)}>
                      <span className="problem-dot" aria-hidden="true" />
                      <span className="problem-body">
                        <span className="problem-message">{issue.message}</span>
                        {issue.hint && <span className="problem-hint">{issue.hint}</span>}
                        <span className="problem-meta">
                          <span>{readable(issue.code)}</span>
                          <code>{issue.path || 'document'}</code>
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
