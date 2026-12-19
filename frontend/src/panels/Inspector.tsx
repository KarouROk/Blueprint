import type { Selection } from '@/components/Canvas';
import {
  addRule,
  displayName,
  removeItem,
  removeState,
  removeTransition,
  renameActor,
  renameEvent,
  toIdentifier,
  uniqueId,
  updateItem,
  updateState,
  updateTransition,
} from '@/lib/spec';
import type { Issue, Value, ValueType, WorkflowSpec } from '@/lib/types';
import { CheckboxField, Section, SelectField, TextField } from './fields';

interface InspectorProps {
  spec: WorkflowSpec;
  selection: Selection;
  issues: Issue[];
  onChange: (spec: WorkflowSpec) => void;
  onSelect: (selection: Selection) => void;
}

export function Inspector(props: InspectorProps) {
  const { spec, selection } = props;
  if (selection?.kind === 'state' && spec.states.some((s) => s.id === selection.id)) {
    return <StateForm {...props} id={selection.id} />;
  }
  if (selection?.kind === 'transition' && spec.transitions.some((t) => t.id === selection.id)) {
    return <TransitionForm {...props} id={selection.id} />;
  }
  return <SpecForm {...props} />;
}

function Problems({ issues, element }: { issues: Issue[]; element: string }) {
  const own = issues.filter((issue) => issue.element === element && issue.severity !== 'info');
  if (!own.length) return null;
  return (
    <ul className="inline-problems">
      {own.map((issue, index) => (
        <li key={index} className={`is-${issue.severity}`}>
          {issue.message}
          {issue.hint && <span className="problem-hint"> {issue.hint}</span>}
        </li>
      ))}
    </ul>
  );
}

// --------------------------------------------------------------------------

function StateForm({ spec, id, issues, onChange, onSelect }: InspectorProps & { id: string }) {
  const state = spec.states.find((s) => s.id === id)!;
  const outgoing = spec.transitions.filter((t) => t.source === id);
  const incoming = spec.transitions.filter((t) => t.target === id && t.source !== id);
  const rename = (value: string) => {
    const next = toIdentifier(value, 'state');
    if (next === id) return;
    const free = uniqueId(next, spec.states.map((s) => s.id));
    onChange(updateState(spec, id, { id: free }));
    onSelect({ kind: 'state', id: free });
  };

  return (
    <div className="inspector">
      <h2>{displayName(state)}</h2>
      <Problems issues={issues} element={id} />
      <TextField label="Name" value={state.name ?? ''} onCommit={(name) => onChange(updateState(spec, id, { name }))} />
      <TextField label="Id" code value={id} onCommit={rename} hint="Used in code and by other states. Renaming updates every reference." />
      <TextField
        label="Description"
        multiline
        value={state.description ?? ''}
        onCommit={(description) => onChange(updateState(spec, id, { description }))}
      />
      <CheckboxField
        label="Terminal state (the workflow ends here)"
        checked={Boolean(state.terminal)}
        onChange={(terminal) => onChange(updateState(spec, id, { terminal }))}
      />
      <div className="button-row">
        <button type="button" disabled={spec.initial_state === id} onClick={() => onChange({ ...spec, initial_state: id })}>
          {spec.initial_state === id ? 'This is the start state' : 'Start here'}
        </button>
        <button
          type="button"
          className="is-danger"
          disabled={spec.states.length === 1}
          onClick={() => {
            onChange(removeState(spec, id));
            onSelect(null);
          }}
        >
          Delete state
        </button>
      </div>
      <TransitionList title="Leaves by" transitions={outgoing} show="target" onSelect={onSelect} />
      <TransitionList title="Entered by" transitions={incoming} show="source" onSelect={onSelect} />
    </div>
  );
}

function TransitionList({
  title,
  transitions,
  show,
  onSelect,
}: {
  title: string;
  transitions: WorkflowSpec['transitions'];
  show: 'source' | 'target';
  onSelect: InspectorProps['onSelect'];
}) {
  return (
    <Section title={title}>
      {transitions.length === 0 ? (
        <p className="muted">None yet.</p>
      ) : (
        <ul className="link-list">
          {transitions.map((t) => (
            <li key={t.id}>
              <button type="button" className="link" onClick={() => onSelect({ kind: 'transition', id: t.id })}>
                <code>{t.event}</code> {show === 'target' ? 'to' : 'from'} {t[show]}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// --------------------------------------------------------------------------

function TransitionForm({ spec, id, issues, onChange, onSelect }: InspectorProps & { id: string }) {
  const transition = spec.transitions.find((t) => t.id === id)!;
  const update = (patch: Partial<typeof transition>) => onChange(updateTransition(spec, id, patch));
  const states = spec.states.map((s) => ({ value: s.id, label: displayName(s) }));

  return (
    <div className="inspector">
      <h2>
        <code>{transition.event}</code>
      </h2>
      <Problems issues={issues} element={id} />
      <TextField
        label="Event"
        code
        list="event-options"
        value={transition.event}
        onCommit={(value) => update({ event: toIdentifier(value, 'event') })}
        hint="Pick an existing event or type a new name to declare it."
      />
      <datalist id="event-options">
        {spec.events.map((e) => (
          <option key={e.id} value={e.id} />
        ))}
      </datalist>
      <div className="field-pair">
        <SelectField label="From" value={transition.source} options={states} onChange={(source) => update({ source })} />
        <SelectField label="To" value={transition.target} options={states} onChange={(target) => update({ target })} />
      </div>
      <SelectField
        label="Triggered by"
        value={transition.actor ?? ''}
        options={[{ value: '', label: 'Anyone' }, ...spec.actors.map((a) => ({ value: a.id, label: displayName(a) }))]}
        onChange={(actor) => update({ actor: actor || null })}
      />
      <TextField
        label="Guard"
        code
        value={transition.guard ?? ''}
        placeholder="e.g. amount <= limit"
        onCommit={(guard) => update({ guard: guard.trim() || null })}
        hint="Only fires when this condition holds. Leave empty to always allow it."
      />
      <TextField label="Description" multiline value={transition.description ?? ''} onCommit={(description) => update({ description })} />
      <TextField
        label="Id"
        code
        value={id}
        onCommit={(value) => {
          const next = uniqueId(toIdentifier(value, 'transition'), spec.transitions.map((t) => t.id));
          if (value === id) return;
          update({ id: next });
          onSelect({ kind: 'transition', id: next });
        }}
      />
      <div className="button-row">
        <button
          type="button"
          className="is-danger"
          onClick={() => {
            onChange(removeTransition(spec, id));
            onSelect(null);
          }}
        >
          Delete transition
        </button>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------

const TYPES: { value: ValueType; label: string }[] = [
  { value: 'number', label: 'Number' },
  { value: 'boolean', label: 'True / false' },
  { value: 'string', label: 'Text' },
];

function parseDefault(type: ValueType, text: string): Value {
  if (type === 'number') return Number(text) || 0;
  if (type === 'boolean') return text === 'true';
  return text;
}

function SpecForm({ spec, issues, onChange }: InspectorProps) {
  const ids = (key: 'events' | 'actors' | 'variables') => spec[key].map((item) => item.id);
  const add = (key: 'events' | 'actors' | 'variables', base: string, extra: object = {}) =>
    onChange({ ...spec, [key]: [...spec[key], { id: uniqueId(base, ids(key)), ...extra }] });

  return (
    <div className="inspector">
      <h2>Workflow</h2>
      <p className="muted">Select a state or transition to edit it. Double-click the canvas to add a state.</p>
      <TextField label="Name" value={spec.name} onCommit={(name) => onChange({ ...spec, name })} />
      <div className="field-pair">
        <TextField label="File id" code value={spec.id} onCommit={(id) => onChange({ ...spec, id: toIdentifier(id, 'workflow') })} />
        <TextField label="Version" value={spec.version ?? ''} onCommit={(version) => onChange({ ...spec, version })} />
      </div>
      <TextField label="Description" multiline value={spec.description ?? ''} onCommit={(description) => onChange({ ...spec, description })} />
      <SelectField
        label="Start state"
        value={spec.initial_state}
        options={spec.states.map((s) => ({ value: s.id, label: displayName(s) }))}
        onChange={(initial_state) => onChange({ ...spec, initial_state })}
      />

      <Section title="Events" action={<button type="button" onClick={() => add('events', 'event')}>Add event</button>}>
        {spec.events.map((event, index) => (
          <div className="row" key={index}>
            <TextField label="Id" code value={event.id} onCommit={(value) => onChange(renameEvent(spec, event.id, toIdentifier(value, 'event')))} />
            <TextField label="Description" value={event.description ?? ''} onCommit={(description) => onChange(updateItem(spec, 'events', index, { description }))} />
            <RemoveButton label={`Remove event ${event.id}`} onClick={() => onChange(removeItem(spec, 'events', index))} />
          </div>
        ))}
      </Section>

      <Section title="Actors" action={<button type="button" onClick={() => add('actors', 'actor')}>Add actor</button>}>
        {spec.actors.map((actor, index) => (
          <div className="row" key={index}>
            <TextField label="Id" code value={actor.id} onCommit={(value) => onChange(renameActor(spec, actor.id, toIdentifier(value, 'actor')))} />
            <TextField label="Name" value={actor.name ?? ''} onCommit={(name) => onChange(updateItem(spec, 'actors', index, { name }))} />
            <RemoveButton label={`Remove actor ${actor.id}`} onClick={() => onChange(removeItem(spec, 'actors', index))} />
          </div>
        ))}
      </Section>

      <Section
        title="Variables"
        action={<button type="button" onClick={() => add('variables', 'value', { type: 'number', default: 0 })}>Add variable</button>}
      >
        <p className="muted">Data that guards and rules can read.</p>
        {spec.variables.map((variable, index) => (
          <div className="row" key={index}>
            <TextField label="Id" code value={variable.id} onCommit={(id) => onChange(updateItem(spec, 'variables', index, { id: toIdentifier(id, 'value') }))} />
            <SelectField
              label="Type"
              value={variable.type}
              options={TYPES}
              onChange={(type) => onChange(updateItem(spec, 'variables', index, { type: type as ValueType, default: parseDefault(type as ValueType, '') }))}
            />
            <TextField
              label="Default"
              code
              value={String(variable.default ?? '')}
              onCommit={(text) => onChange(updateItem(spec, 'variables', index, { default: parseDefault(variable.type, text) }))}
            />
            <RemoveButton label={`Remove variable ${variable.id}`} onClick={() => onChange(removeItem(spec, 'variables', index))} />
          </div>
        ))}
      </Section>

      <Section title="Rules" action={<button type="button" onClick={() => onChange(addRule(spec))}>Add rule</button>}>
        <p className="muted">Conditions that must always hold in the listed states (all states if empty).</p>
        {spec.rules.map((rule, index) => (
          <div className="rule" key={index}>
            <Problems issues={issues} element={rule.id} />
            <TextField label="Condition" code value={rule.condition} onCommit={(condition) => onChange(updateItem(spec, 'rules', index, { condition }))} />
            <TextField
              label="In states"
              code
              value={(rule.states ?? []).join(', ')}
              placeholder="all states"
              onCommit={(text) =>
                onChange(updateItem(spec, 'rules', index, { states: text.split(',').map((s) => s.trim()).filter(Boolean) }))
              }
            />
            <div className="row">
              <TextField label="Id" code value={rule.id} onCommit={(id) => onChange(updateItem(spec, 'rules', index, { id: toIdentifier(id, 'rule') }))} />
              <RemoveButton label={`Remove rule ${rule.id}`} onClick={() => onChange(removeItem(spec, 'rules', index))} />
            </div>
          </div>
        ))}
      </Section>
    </div>
  );
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className="icon-button" aria-label={label} title={label} onClick={onClick}>
      ×
    </button>
  );
}
