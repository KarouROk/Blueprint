import {
  Background,
  BackgroundVariant,
  ConnectionMode,
  Controls,
  Panel,
  ReactFlow,
  useNodesState,
  useReactFlow,
  type Connection,
  type NodeChangeset,
  type NodeTypes,
  type EdgeTypes,
} from '@xyflow/react';
import { useCallback, useEffect, useMemo, useState, type MouseEvent, type ReactNode } from 'react';
import type { DraftDiff } from '@/lib/diff';
import { EditorContext, type EditorView, type SimulationView } from '@/lib/editorContext';
import {
  NODE_HEIGHT,
  NODE_WIDTH,
  buildEdges,
  buildNodes,
  organicLayout,
  tidyLayout,
  type StateNode as StateNodeType,
} from '@/lib/graph';
import { addState, addTransition, moveStates, removeState, removeTransition } from '@/lib/spec';
import type { Issue, WorkflowSpec } from '@/lib/types';
import { StateNode } from './StateNode';
import { TransitionEdge } from './TransitionEdge';

export type Selection = { kind: 'state' | 'transition'; id: string } | null;

const nodeTypes: NodeTypes = { state: StateNode };
// Padding is in pixels; the zoom cap keeps small workflows from being blown up.
const FIT = { padding: 56, maxZoom: 1.1 };
const edgeTypes: EdgeTypes = { transition: TransitionEdge };

interface CanvasProps {
  spec: WorkflowSpec;
  issues: Issue[];
  simulation: SimulationView | null;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  onChange: (spec: WorkflowSpec) => void;
  /** An assistant draft being previewed: the canvas shows it read-only. */
  diff?: DraftDiff | null;
  children?: ReactNode;
}

export function Canvas({ spec, issues, simulation, selection, onSelect, onChange: edit, diff = null, children }: CanvasProps) {
  const readOnly = diff !== null;
  const onChange = useCallback((next: WorkflowSpec) => !readOnly && edit(next), [readOnly, edit]);
  const [nodes, setNodes, onNodesChange] = useNodesState<StateNodeType>([]);
  const [hovered, setHovered] = useState<string | null>(null);
  const { screenToFlowPosition, fitView } = useReactFlow();

  // Rebuild nodes when the spec changes, keeping positions React Flow already knows.
  useEffect(() => {
    setNodes((previous) =>
      buildNodes(spec, previous).map((node) => ({
        ...node,
        selected: selection?.kind === 'state' && selection.id === node.id,
      })),
    );
  }, [spec, selection, setNodes]);

  const selectedEdge = selection?.kind === 'transition' ? selection.id : null;
  const edges = useMemo(() => buildEdges(spec, selectedEdge), [spec, selectedEdge]);

  // Selection is owned by the app, so React Flow's own select changes are ignored.
  const handleNodesChange = useCallback(
    (changes: NodeChangeset<StateNodeType>) => {
      for (const change of changes.getByType('select')) changes.remove(change);
      onNodesChange(changes);
    },
    [onNodesChange],
  );

  const handleConnect = useCallback(
    ({ source, target }: Connection) => {
      const [next, id] = addTransition(spec, source, target);
      onChange(next);
      onSelect({ kind: 'transition', id });
    },
    [spec, onChange, onSelect],
  );

  const handleDoubleClick = (event: MouseEvent) => {
    if (!(event.target as HTMLElement).classList.contains('react-flow__pane')) return;
    const point = screenToFlowPosition({ x: event.clientX, y: event.clientY });
    const [next, id] = addState(spec, {
      x: Math.round(point.x - NODE_WIDTH / 2),
      y: Math.round(point.y - NODE_HEIGHT / 2),
    });
    onChange(next);
    onSelect({ kind: 'state', id });
  };

  const applyLayout = (layout: (spec: WorkflowSpec) => WorkflowSpec['layout']) => {
    onChange(moveStates(spec, layout(spec) ?? {}));
    window.requestAnimationFrame(() => fitView({ ...FIT, duration: 300 }));
  };

  const view = useMemo<EditorView>(() => {
    const byElement = new Map<string, Issue[]>();
    for (const issue of issues) {
      if (issue.element) byElement.set(issue.element, [...(byElement.get(issue.element) ?? []), issue]);
    }
    let focus: EditorView['focus'] = null;
    if (hovered) {
      const touching = spec.transitions.filter((t) => t.source === hovered || t.target === hovered);
      focus = {
        transitions: new Set(touching.map((t) => t.id)),
        states: new Set([hovered, ...touching.flatMap((t) => [t.source, t.target])]),
      };
    }
    return {
      issues: byElement,
      simulation,
      focus,
      diff,
      selectTransition: (id) => !readOnly && onSelect({ kind: 'transition', id }),
    };
  }, [issues, simulation, hovered, spec.transitions, onSelect, diff, readOnly]);

  return (
    <EditorContext.Provider value={view}>
      <div className={`canvas${readOnly ? ' is-preview' : ''}`} onDoubleClick={readOnly ? undefined : handleDoubleClick}>
        <ArrowMarkers />
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          onNodesChange={handleNodesChange}
          onConnect={handleConnect}
          onNodeClick={(_, node) => !readOnly && onSelect({ kind: 'state', id: node.id })}
          onEdgeClick={(_, edge) => !readOnly && onSelect({ kind: 'transition', id: edge.id })}
          nodesDraggable={!readOnly}
          nodesConnectable={!readOnly}
          deleteKeyCode={readOnly ? null : undefined}
          onPaneClick={() => onSelect(null)}
          onNodeMouseEnter={(_, node) => setHovered(node.id)}
          onNodeMouseLeave={() => setHovered(null)}
          onNodeDragStop={(_, node) => onChange(moveStates(spec, { [node.id]: node.position }))}
          onDelete={({ nodes: deletedNodes, edges: deletedEdges }) => {
            let next = spec;
            deletedEdges.forEach((edge) => (next = removeTransition(next, edge.id)));
            deletedNodes.forEach((node) => (next = removeState(next, node.id)));
            onChange(next);
            onSelect(null);
          }}
          elevateEdgesOnSelect={false}
          connectionMode={ConnectionMode.Loose}
          multiSelectionKeyCode={null}
          selectionKeyCode={null}
          zoomOnDoubleClick={false}
          fitView
          fitViewOptions={FIT}
          minZoom={0.2}
          proOptions={{ hideAttribution: true }}
        >
          {/* A drafting grid that pans and zooms with the sheet: fine lines plus a cross every fifth square. */}
          <Background id="grid" variant={BackgroundVariant.Lines} gap={24} lineWidth={1} color="var(--grid-line)" />
          <Background id="marks" variant={BackgroundVariant.Cross} gap={120} size={7} lineWidth={1} color="var(--grid-cross)" />
          <Controls showInteractive={false} position="bottom-left" />
          {!readOnly && (
          <Panel position="top-left" className="canvas-tools">
            <button type="button" onClick={() => applyLayout(tidyLayout)}>
              Tidy layout
            </button>
            <button type="button" onClick={() => applyLayout(organicLayout)}>
              Organic layout
            </button>
            <button type="button" onClick={() => fitView({ ...FIT, duration: 300 })}>
              Fit
            </button>
          </Panel>
          )}
          {children}
        </ReactFlow>
      </div>
    </EditorContext.Provider>
  );
}

/** Arrowheads for each edge state; referenced by id from the edge paths. */
function ArrowMarkers() {
  const colours = {
    ink: 'var(--edge)',
    selected: 'var(--highlight)',
    active: 'var(--go)',
    error: 'var(--pencil)',
    added: 'var(--go)',
    removed: 'var(--pencil)',
    changed: 'var(--amber)',
  };
  return (
    <svg className="markers" aria-hidden="true">
      <defs>
        {Object.entries(colours).map(([name, colour]) => (
          <marker
            key={name}
            id={`arrow-${name}`}
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="7"
            markerHeight="7"
            orient="auto-start-reverse"
          >
            <path d="M 0.5 1 L 9.5 5 L 0.5 9 L 3 5 z" style={{ fill: colour }} />
          </marker>
        ))}
      </defs>
    </svg>
  );
}
