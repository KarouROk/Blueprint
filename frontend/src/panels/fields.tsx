import { useId, useState, type ReactNode } from 'react';

interface TextFieldProps {
  label: string;
  value: string;
  onCommit: (value: string) => void;
  code?: boolean;
  multiline?: boolean;
  placeholder?: string;
  hint?: ReactNode;
  list?: string;
}

/** A text input that edits a draft and commits on blur or Enter (Escape reverts),
 *  so each finished edit becomes one undo step instead of one per keystroke. */
export function TextField({ label, value, onCommit, code, multiline, placeholder, hint, list }: TextFieldProps) {
  const id = useId();
  const [draft, setDraft] = useState(value);
  // When the value changes from outside (undo, rename), drop the stale draft.
  const [shown, setShown] = useState(value);
  if (value !== shown) {
    setShown(value);
    setDraft(value);
  }

  const commit = () => {
    if (draft !== value) onCommit(draft);
  };
  const shared = {
    id,
    value: draft,
    placeholder,
    className: code ? 'is-code' : undefined,
    onChange: (event: { target: { value: string } }) => setDraft(event.target.value),
    onBlur: commit,
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === 'Escape') setDraft(value);
      if (event.key === 'Enter' && !multiline) commit();
    },
  };
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {multiline ? <textarea rows={3} {...shared} /> : <input type="text" list={list} spellCheck={!code} {...shared} />}
      {hint && <div className="field-hint">{hint}</div>}
    </div>
  );
}

interface SelectFieldProps {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}

export function SelectField({ label, value, options, onChange }: SelectFieldProps) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function CheckboxField({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return (
    <label className="checkbox">
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  );
}

export function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="section">
      <header className="section-header">
        <h3>{title}</h3>
        {action}
      </header>
      {children}
    </section>
  );
}
