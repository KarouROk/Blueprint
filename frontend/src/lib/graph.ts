// Turns a specification into React Flow nodes and edges, lays them out and
// computes the "floating" edge geometry (lines that meet the node borders).
import dagre from '@dagrejs/dagre';
import type { Edge, Node } from '@xyflow/react';
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force';
import type { SimulationLinkDatum, SimulationNodeDatum } from 'd3-force';
import type { Position, State, Transition, WorkflowSpec } from './types';

export const NODE_WIDTH = 176;
export const NODE_HEIGHT = 58;

export type StateNodeData = { state: State; initial: boolean };
export type StateNode = Node<StateNodeData, 'state'>;
export type TransitionEdgeData = { transition: Transition; offset: number };
export type TransitionEdge = Edge<TransitionEdgeData, 'transition'>;

export function buildNodes(spec: WorkflowSpec, previous: StateNode[] = []): StateNode[] {
  const before = new Map(previous.map((node) => [node.id, node]));
  const missing = spec.states.some((s) => !spec.layout?.[s.id] && !before.has(s.id));
  const fallback = missing ? tidyLayout(spec) : {};
  return spec.states.map((state) => {
    const old = before.get(state.id);
    return {
      ...old,
      id: state.id,
      type: 'state',
      position: spec.layout?.[state.id] ?? old?.position ?? fallback[state.id] ?? { x: 0, y: 0 },
      data: { state, initial: state.id === spec.initial_state },
    };
  });
}

/** Give every state a position, laying out the ones that have none yet. */
export function withLayout(spec: WorkflowSpec): WorkflowSpec {
  const layout = spec.layout ?? {};
  if (spec.states.every((s) => layout[s.id])) return spec;
  const tidy = tidyLayout(spec);
  return { ...spec, layout: { ...tidy, ...layout } };
}

export function buildEdges(spec: WorkflowSpec, selected: string | null): TransitionEdge[] {
  const offsets = edgeOffsets(spec.transitions);
  return spec.transitions.map((transition) => ({
    id: transition.id,
    type: 'transition',
    source: transition.source,
    target: transition.target,
    selected: transition.id === selected,
    data: { transition, offset: offsets.get(transition.id) ?? 0 },
  }));
}

/**
 * Transitions between the same two states would be drawn on top of each other,
 * so each one gets a signed offset that bends it into its own curve. Offsets are
 * flipped for the reverse direction so that "a -> b" and "b -> a" bend apart.
 * Self-loops get their index instead, so they nest above the state.
 */
export function edgeOffsets(transitions: Transition[]): Map<string, number> {
  const groups = new Map<string, Transition[]>();
  for (const t of transitions) {
    const key = t.source === t.target ? `loop:${t.source}` : [t.source, t.target].sort().join('|');
    groups.set(key, [...(groups.get(key) ?? []), t]);
  }
  const offsets = new Map<string, number>();
  for (const group of groups.values()) {
    group.forEach((t, index) => {
      if (t.source === t.target) {
        offsets.set(t.id, index);
      } else {
        const direction = t.source < t.target ? 1 : -1;
        offsets.set(t.id, group.length === 1 ? 0 : (index - (group.length - 1) / 2) * direction);
      }
    });
  }
  return offsets;
}

// --------------------------------------------------------------------------
// Layouts
// --------------------------------------------------------------------------

/** Roughly how much room a transition label takes, so layouts can leave space for it. */
export function labelSize(transition: Transition): { width: number; height: number } {
  const guard = transition.guard ? Math.min(transition.guard.length + 2, 30) : 0;
  const chars = Math.max(transition.event.length, guard);
  return { width: Math.min(220, chars * 7 + 14), height: transition.guard ? 38 : 20 };
}

/** A tidy top-to-bottom layered layout (dagre) that leaves room for the labels. */
export function tidyLayout(spec: WorkflowSpec): Record<string, Position> {
  const graph = new dagre.graphlib.Graph({ multigraph: true });
  graph.setGraph({ rankdir: 'TB', nodesep: 60, ranksep: 70, edgesep: 30, marginx: 20, marginy: 20 });
  spec.states.forEach((s) => graph.setNode(s.id, { width: NODE_WIDTH, height: NODE_HEIGHT }));
  const ids = new Set(spec.states.map((s) => s.id));
  spec.transitions
    .filter((t) => ids.has(t.source) && ids.has(t.target) && t.source !== t.target)
    .forEach((t) => graph.setEdge(t.source, t.target, { ...labelSize(t), labelpos: 'c' }, t.id));
  dagre.layout(graph);
  return Object.fromEntries(
    spec.states.map((s) => {
      const { x, y } = graph.node(s.id);
      return [s.id, { x: Math.round(x - NODE_WIDTH / 2), y: Math.round(y - NODE_HEIGHT / 2) }];
    }),
  );
}

type ForceNode = SimulationNodeDatum & { id: string };

/** An organic, force-directed layout: linked states attract, all states repel. */
export function organicLayout(spec: WorkflowSpec): Record<string, Position> {
  const nodes: ForceNode[] = spec.states.map((s) => ({ id: s.id }));
  const ids = new Set(nodes.map((n) => n.id));
  const links: SimulationLinkDatum<ForceNode>[] = spec.transitions
    .filter((t) => ids.has(t.source) && ids.has(t.target) && t.source !== t.target)
    .map((t) => ({ source: t.source, target: t.target }));
  const simulation = forceSimulation(nodes)
    .force('link', forceLink<ForceNode, SimulationLinkDatum<ForceNode>>(links).id((n) => n.id).distance(210))
    .force('charge', forceManyBody().strength(-1100))
    .force('collide', forceCollide(NODE_WIDTH * 0.7))
    .force('x', forceX(0).strength(0.05))
    .force('y', forceY(0).strength(0.05))
    .stop();
  simulation.tick(400);
  return Object.fromEntries(
    nodes.map((n) => [n.id, { x: Math.round(n.x ?? 0), y: Math.round(n.y ?? 0) }]),
  );
}

// --------------------------------------------------------------------------
// Floating edge geometry
// --------------------------------------------------------------------------

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface EdgeGeometry {
  path: string;
  labelX: number;
  labelY: number;
  /** Which way the label extends from its point: (0, 0) centres it, (1, 0) puts it on the right. */
  anchorX: number;
  anchorY: number;
}

const centre = (box: Box): Position => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 });

/** The point where a ray from the box centre towards `toward` leaves the box. */
export function borderPoint(box: Box, toward: Position): Position {
  const c = centre(box);
  const dx = toward.x - c.x;
  const dy = toward.y - c.y;
  if (dx === 0 && dy === 0) return c;
  const scale = Math.min(
    dx === 0 ? Infinity : box.width / 2 / Math.abs(dx),
    dy === 0 ? Infinity : box.height / 2 / Math.abs(dy),
  );
  return { x: c.x + dx * scale, y: c.y + dy * scale };
}

/** A curve from one box to another, bent sideways by `offset` (0 means straight). */
export function transitionGeometry(source: Box, target: Box, offset: number): EdgeGeometry {
  const a = centre(source);
  const b = centre(target);
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const bend = offset * 64;
  // Unit normal of the a -> b line; the control point is the midpoint pushed along it.
  const normal = { x: -(b.y - a.y) / length, y: (b.x - a.x) / length };
  const control = {
    x: (a.x + b.x) / 2 + normal.x * bend,
    y: (a.y + b.y) / 2 + normal.y * bend,
  };
  const start = borderPoint(source, offset ? control : b);
  const end = borderPoint(target, offset ? control : a);
  // Point at t = 0.5 on the quadratic curve, where the label goes.
  const labelX = 0.25 * start.x + 0.5 * control.x + 0.25 * end.x;
  const labelY = 0.25 * start.y + 0.5 * control.y + 0.25 * end.y;
  // A bent curve keeps its label on the outside of the bend, so the labels of
  // transitions between the same two states never cover each other.
  return {
    path: `M ${start.x} ${start.y} Q ${control.x} ${control.y} ${end.x} ${end.y}`,
    labelX,
    labelY,
    anchorX: bend ? normal.x * Math.sign(bend) : 0,
    anchorY: bend ? normal.y * Math.sign(bend) : 0,
  };
}

/** A loop drawn above a box for a transition that returns to the same state. */
export function loopGeometry(box: Box, index: number): EdgeGeometry {
  const c = centre(box);
  const top = box.y;
  const height = 54 + index * 26;
  const spread = 24 + index * 8;
  return {
    path: `M ${c.x - spread} ${top} C ${c.x - spread * 2.4} ${top - height}, ${
      c.x + spread * 2.4
    } ${top - height}, ${c.x + spread} ${top}`,
    labelX: c.x,
    labelY: top - height * 0.75,
    anchorX: 0,
    anchorY: -1,
  };
}
