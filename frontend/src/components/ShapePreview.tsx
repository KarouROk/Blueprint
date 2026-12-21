import type { Preview } from '@/lib/types';

/** A workflow drawn at thumbnail size: states as small rounded marks, transitions as hairlines. */
export function ShapePreview({ preview, className }: { preview: Preview | null | undefined; className?: string }) {
  const W = 160;
  const H = 100;
  const pad = 14;
  if (!preview || preview.nodes.length === 0) return <div className={`shape-preview is-empty ${className ?? ''}`} />;
  const at = (n: { x: number; y: number }) => ({ x: pad + n.x * (W - 2 * pad), y: pad + n.y * (H - 2 * pad) });
  return (
    <svg className={`shape-preview ${className ?? ''}`} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
      {preview.edges.map(([a, b]) => {
        const p = at(preview.nodes[a]);
        const q = at(preview.nodes[b]);
        return <line key={`${a}-${b}`} x1={p.x} y1={p.y} x2={q.x} y2={q.y} className="shape-edge" />;
      })}
      {preview.nodes.map((node, index) => {
        const { x, y } = at(node);
        return (
          <g key={index} className={node.initial ? 'shape-node is-initial' : node.terminal ? 'shape-node is-terminal' : 'shape-node'}>
            {node.terminal && <rect x={x - 9} y={y - 5.5} width={18} height={11} rx={4} className="shape-ring" />}
            <rect x={x - 7} y={y - 3.5} width={14} height={7} rx={2.5} />
          </g>
        );
      })}
    </svg>
  );
}
