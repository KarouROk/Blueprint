/**
 * The landing page's one orchestrated moment, played once on load: a purchase
 * approval workflow is drawn, the validator catches a state nothing leads to,
 * the missing transition is drawn in, the check turns green, and a token then
 * keeps walking the happy path. Pure SVG and CSS; static with reduced motion.
 */
const W = 132;
const H = 38;

const nodes = [
  { id: 'draft', label: 'Draft', x: 194, y: 34 },
  { id: 'review', label: 'Manager review', x: 194, y: 134 },
  { id: 'approved', label: 'Approved', x: 60, y: 244 },
  { id: 'rejected', label: 'Rejected', x: 328, y: 244, terminal: true },
  { id: 'ordered', label: 'Ordered', x: 60, y: 344, terminal: true },
];

const edges = [
  { id: 'submit', d: 'M260 72 L260 134', label: 'submit', lx: 260, ly: 103 },
  { id: 'approve', d: 'M240 172 C240 212 126 204 126 244', label: 'approve', guard: 'amount <= 5000', lx: 168, ly: 204 },
  { id: 'reject', d: 'M280 172 C280 212 394 204 394 244', label: 'reject', lx: 352, ly: 204 },
  { id: 'order', d: 'M126 282 L126 344', label: 'place_order', lx: 126, ly: 313, fix: true },
];

export function HeroSheet() {
  return (
    <div className="hero-sheet" aria-label="A purchase approval workflow being drawn, checked, fixed and simulated" role="img">
      <svg viewBox="0 0 520 420" aria-hidden="true">
        <defs>
          <marker id="hero-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0.5 1 L 9.5 5 L 0.5 9 L 3 5 z" className="hero-arrowhead" />
          </marker>
        </defs>

        <g className="hero-initial">
          <circle cx="166" cy="53" r="5" />
          <path d="M171 53 H190" markerEnd="url(#hero-arrow)" />
        </g>

        {edges.map((edge, i) => (
          <g key={edge.id} className={`hero-edge${edge.fix ? ' is-fix' : ''}`} style={{ animationDelay: edge.fix ? undefined : `${1 + i * 0.22}s` }}>
            <path d={edge.d} pathLength={1} markerEnd="url(#hero-arrow)" />
            <foreignObject x={edge.lx - 70} y={edge.ly - (edge.guard ? 17 : 11)} width="140" height={edge.guard ? 34 : 22}>
              <div className="hero-label">
                <span>{edge.label}</span>
                {edge.guard && <code>[{edge.guard}]</code>}
              </div>
            </foreignObject>
          </g>
        ))}

        {nodes.map((node, i) => (
          <g
            key={node.id}
            className={`hero-node${node.terminal ? ' is-terminal' : ''}${node.id === 'ordered' ? ' is-flagged' : ''}`}
            style={{ animationDelay: `${0.15 + i * 0.12}s` }}
          >
            {node.terminal && <rect x={node.x - 4} y={node.y - 4} width={W + 8} height={H + 8} rx={14} className="ring" />}
            <rect x={node.x} y={node.y} width={W} height={H} rx={10} />
            <text x={node.x + W / 2} y={node.y + H / 2 + 5} textAnchor="middle">
              {node.label}
            </text>
          </g>
        ))}

        <circle r="6" className="hero-token">
          <animateMotion
            dur="3.4s"
            begin="5.2s"
            repeatCount="indefinite"
            path="M260 53 L260 153 C240 212 126 204 126 263 L126 363"
            keyPoints="0;1;1"
            keyTimes="0;0.8;1"
            calcMode="linear"
          />
        </circle>
      </svg>

      <div className="hero-check" aria-hidden="true">
        <span className="check-step is-checking">Checking…</span>
        <span className="check-step is-problem">
          <strong>UNREACHABLE_STATE</strong> Nothing leads to “Ordered”.
        </span>
        <span className="check-step is-valid">Valid: 5 states, 4 transitions, 0 problems</span>
      </div>
    </div>
  );
}
