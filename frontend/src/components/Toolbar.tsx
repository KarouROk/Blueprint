import type { SpecSummary } from '@/lib/types';
import { ThemeToggle } from './ThemeToggle';

interface ToolbarProps {
  specs: SpecSummary[];
  currentId: string | null;
  dirty: boolean;
  canUndo: boolean;
  canRedo: boolean;
  message: { text: string; tone: 'info' | 'error' } | null;
  onOpen: (id: string) => void;
  onNew: () => void;
  onSave: () => void;
  onDelete: () => void;
  onUndo: () => void;
  onRedo: () => void;
}

export function Toolbar(props: ToolbarProps) {
  const { specs, currentId, dirty, message } = props;
  const unsavedNew = currentId !== null && !specs.some((s) => s.id === currentId);
  return (
    <header className="toolbar">
      <div className="brand">
        <svg viewBox="0 0 32 32" aria-hidden="true">
          <circle cx="8" cy="16" r="3.5" />
          <path d="M11.5 16h6" />
          <rect x="18" y="10" width="11" height="12" rx="3.5" />
        </svg>
        <span>Blueprint</span>
      </div>

      <label className="spec-picker">
        <span className="visually-hidden">Specification</span>
        <select value={currentId ?? ''} onChange={(event) => props.onOpen(event.target.value)}>
          {unsavedNew && <option value={currentId}>{currentId} (new)</option>}
          {specs.map((spec) => (
            <option key={spec.id} value={spec.id} disabled={!spec.readable}>
              {spec.readable ? spec.name : `${spec.id}.json (unreadable)`}
              {spec.errors ? `, ${spec.errors} ${spec.errors === 1 ? 'error' : 'errors'}` : ''}
            </option>
          ))}
        </select>
      </label>

      <p className={`toolbar-message${message?.tone === 'error' ? ' is-error' : ''}`} role="status">
        {message?.text}
      </p>

      <div className="toolbar-actions">
        <div className="toolbar-group">
          <button type="button" className="icon" onClick={props.onUndo} disabled={!props.canUndo} aria-label="Undo" title="Undo (Ctrl+Z)">
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <path d="M7.5 5 4 8.5 7.5 12" />
              <path d="M4.5 8.5h7a4 4 0 0 1 0 8H9" />
            </svg>
          </button>
          <button type="button" className="icon" onClick={props.onRedo} disabled={!props.canRedo} aria-label="Redo" title="Redo (Ctrl+Shift+Z)">
            <svg viewBox="0 0 20 20" aria-hidden="true">
              <path d="M12.5 5 16 8.5 12.5 12" />
              <path d="M15.5 8.5h-7a4 4 0 0 0 0 8H11" />
            </svg>
          </button>
        </div>
        <div className="toolbar-group">
          <button type="button" className="is-quiet" onClick={props.onNew}>
            New
          </button>
          <button type="button" className="is-quiet" onClick={props.onDelete} disabled={!currentId || unsavedNew}>
            Delete
          </button>
          <ThemeToggle />
        </div>
        <button type="button" className="save is-primary" onClick={props.onSave} disabled={!dirty} title="Save (Ctrl+S)">
          {dirty ? 'Save' : 'Saved'}
        </button>
      </div>
    </header>
  );
}
