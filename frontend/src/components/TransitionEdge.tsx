import { BaseEdge, EdgeLabelRenderer, useInternalNode, type EdgeProps, type InternalNode } from '@xyflow/react';
import { worstSeverity, useEditorView } from '@/lib/editorContext';
import {
  NODE_HEIGHT,
  NODE_WIDTH,
  loopGeometry,
  transitionGeometry,
  type Box,
  type TransitionEdge as TransitionEdgeType,
} from '@/lib/graph';

function boxOf(node: InternalNode): Box {
  return {
    ...node.internals.positionAbsolute,
    width: node.measured.width ?? NODE_WIDTH,
    height: node.measured.height ?? NODE_HEIGHT,
  };
}

/** A curved transition that meets the state borders, labelled "event [guard]". */
export function TransitionEdge({ id, source, target, data, selected }: EdgeProps<TransitionEdgeType>) {
  const view = useEditorView();
  const sourceNode = useInternalNode(source);
  const targetNode = useInternalNode(target);
  if (!sourceNode || !targetNode || !data) return null;

  const geometry =
    source === target
      ? loopGeometry(boxOf(sourceNode), data.offset)
      : transitionGeometry(boxOf(sourceNode), boxOf(targetNode), data.offset);

  const severity = worstSeverity(view.issues.get(id) ?? []);
  const simulation = view.simulation;
  const state = selected
    ? 'selected'
    : simulation?.last === id
      ? 'active'
      : severity === 'error'
        ? 'error'
        : 'ink';
  const classes = [
    'transition',
    `is-${state}`,
    simulation?.taken.has(id) && 'is-taken',
    view.focus && !view.focus.transitions.has(id) && 'is-dimmed',
    view.focus?.transitions.has(id) && 'is-focused',
  ]
    .filter(Boolean)
    .join(' ');
  const { transition } = data;
  const { labelX, labelY, anchorX, anchorY } = geometry;
  // Shift the label so it grows away from its curve, then move it to the curve point.
  const transform =
    `translate(${-50 + anchorX * 50}%, ${-50 + anchorY * 50}%) ` +
    `translate(${labelX + anchorX * 4}px, ${labelY + anchorY * 4}px)`;

  return (
    <>
      <BaseEdge id={id} path={geometry.path} className={classes} markerEnd={`url(#arrow-${state})`} interactionWidth={18} />
      <EdgeLabelRenderer>
        <button
          type="button"
          className={`transition-label nodrag nopan ${classes}`}
          style={{ transform }}
          onClick={() => view.selectTransition(id)}
          title={transition.description || undefined}
        >
          <span className="transition-event">{transition.event}</span>
          {transition.guard && <span className="transition-guard">[{transition.guard}]</span>}
        </button>
      </EdgeLabelRenderer>
    </>
  );
}
