import type { CSSProperties } from 'react';
import { Handle, Position, useConnection, type NodeProps } from '@xyflow/react';
import { worstSeverity, useEditorView } from '@/lib/editorContext';
import type { StateNode as StateNodeType } from '@/lib/graph';
import { displayName } from '@/lib/spec';

/** A state drawn with UML statechart conventions: a filled dot marks the start,
 *  a double outline marks a terminal state. */
export function StateNode({ id, data, selected }: NodeProps<StateNodeType>) {
  const view = useEditorView();
  const connecting = useConnection((connection) => connection.inProgress);
  const issues = view.issues.get(id) ?? [];
  const severity = worstSeverity(issues);
  const simulation = view.simulation;
  const change = view.diff?.states.get(id);

  const classes = [
    'state-node',
    data.state.terminal && 'is-terminal',
    selected && 'is-selected',
    severity && `has-${severity}`,
    issues.some((issue) => issue.code === 'UNREACHABLE_STATE') && 'is-unreachable',
    simulation?.current === id && 'is-current',
    simulation?.visited.has(id) && 'is-visited',
    view.focus && !view.focus.states.has(id) && 'is-dimmed',
    change && `is-${change}`,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div
      className={classes}
      style={{ '--order': Math.min(data.order ?? 0, 20) } as CSSProperties}
      title={issues.map((issue) => issue.message).join('\n') || data.state.id}>
      {data.initial && <span className="initial-marker" aria-label="Initial state" />}
      {change && <span className="diff-badge">{change === 'added' ? 'New' : change === 'removed' ? 'Removed' : 'Changed'}</span>}
      <div className="state-name">{displayName(data.state)}</div>
      {severity && !change && (
        <span className={`issue-count is-${severity}`} aria-label={`${issues.length} problems`}>
          {issues.filter((issue) => issue.severity !== 'info').length}
        </span>
      )}
      {/* The whole node accepts a dropped connection; drag from the dot to start one. */}
      <Handle
        type="target"
        position={Position.Left}
        isConnectableStart={false}
        className={`drop-zone${connecting ? ' is-active' : ''}`}
      />
      <Handle type="source" position={Position.Right} className="connect-dot" title="Drag to another state to add a transition" />
    </div>
  );
}
