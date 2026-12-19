import { Panel } from '@xyflow/react';
import type { ValidationReport, WorkflowSpec } from '@/lib/types';

interface TitleBlockProps {
  spec: WorkflowSpec;
  report: ValidationReport | null;
  dirty: boolean;
  onShowProblems: () => void;
}

/** The spec's identity and health, laid out like the title block of a technical drawing. */
export function TitleBlock({ spec, report, dirty, onShowProblems }: TitleBlockProps) {
  let status = 'Checking…';
  let tone = 'pending';
  if (report) {
    const parts = [];
    if (report.errors) parts.push(`${report.errors} ${report.errors === 1 ? 'error' : 'errors'}`);
    if (report.warnings) parts.push(`${report.warnings} ${report.warnings === 1 ? 'warning' : 'warnings'}`);
    status = parts.length ? parts.join(', ') : 'Valid';
    tone = report.errors ? 'error' : report.warnings ? 'warning' : 'valid';
  }
  return (
    <Panel position="bottom-right" className="title-block" aria-label="Specification summary">
      <div className="title-block-name">{spec.name || 'Untitled'}</div>
      <dl className="title-block-grid">
        <div>
          <dt>File</dt>
          <dd>{spec.id}.json{dirty ? ' (unsaved)' : ''}</dd>
        </div>
        <div>
          <dt>Version</dt>
          <dd>{spec.version || '0.1.0'}</dd>
        </div>
        <div>
          <dt>States</dt>
          <dd>{spec.states.length}</dd>
        </div>
        <div>
          <dt>Transitions</dt>
          <dd>{spec.transitions.length}</dd>
        </div>
        <div className="title-block-status">
          <dt>Check</dt>
          <dd>
            <button type="button" className={`status is-${tone}`} onClick={onShowProblems}>
              {status}
            </button>
          </dd>
        </div>
      </dl>
    </Panel>
  );
}
