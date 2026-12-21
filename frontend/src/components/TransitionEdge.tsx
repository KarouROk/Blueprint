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

function reducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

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
  const change = view.diff?.transitions.get(id);
  const state = change
    ? change
    : selected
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
      {state === 'active' && !reducedMotion() && (
        // key restarts the token whenever the simulation takes a new step.
        <circle key={simulation?.current} r={4.5} className="sim-token">
          <animateMotion dur="1.1s" repeatCount="indefinite" path={geometry.path} keyPoints="0;1" keyTimes="0;1" calcMode="spline" keySplines="0.45 0 0.25 1" />
        </circle>
      )}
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
