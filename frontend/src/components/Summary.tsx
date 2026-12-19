import { Panel } from '@xyflow/react';
import type { ValidationReport, WorkflowSpec } from '@/lib/types';

interface SummaryProps {
  spec: WorkflowSpec;
  report: ValidationReport | null;
  dirty: boolean;
  onShowProblems: () => void;
}

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;

/** A small card in the corner of the canvas: what this spec is and whether it checks out. */
export function Summary({ spec, report, dirty, onShowProblems }: SummaryProps) {
  let status = 'Checking';
  let tone = 'pending';
  if (report) {
    const parts = [];
    if (report.errors) parts.push(plural(report.errors, 'error'));
    if (report.warnings) parts.push(plural(report.warnings, 'warning'));
    status = parts.length ? parts.join(', ') : 'Valid';
    tone = report.errors ? 'error' : report.warnings ? 'warning' : 'valid';
  }
  return (
    <Panel position="bottom-right" className="summary" aria-label="Specification summary">
      <div className="summary-name">{spec.name || 'Untitled'}</div>
      <div className="summary-meta">
        <span>
          {spec.id}.json{dirty ? ', unsaved' : ''}
        </span>
        <span>v{spec.version || '0.1.0'}</span>
      </div>
      <div className="summary-footer">
        <span className="summary-counts">
          {plural(spec.states.length, 'state')}, {plural(spec.transitions.length, 'transition')}
        </span>
        <button type="button" className={`status is-${tone}`} onClick={onShowProblems}>
          {status}
        </button>
      </div>
    </Panel>
  );
}
