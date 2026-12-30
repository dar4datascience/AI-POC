interface NodeSpec {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

const W = 140;
const H = 46;

// Layout: START → plan → gather → draft → critique → finalize → END on the
// main row; human_approval sits below critique with revise/approve edges.
const NODES: NodeSpec[] = [
  { id: "plan_research", x: 70, y: 47, w: W, h: H },
  { id: "gather_sources", x: 235, y: 47, w: W, h: H },
  { id: "draft_brief", x: 400, y: 47, w: W, h: H },
  { id: "critique_brief", x: 565, y: 47, w: W, h: H },
  { id: "finalize_brief", x: 750, y: 47, w: W, h: H },
  { id: "human_approval", x: 565, y: 195, w: W, h: H },
];

const START = { x: 18, y: 70 };
const END = { x: 945, y: 70 };

const cx = (n: NodeSpec) => n.x + n.w / 2;
const cy = (n: NodeSpec) => n.y + n.h / 2;
const right = (n: NodeSpec) => ({ x: n.x + n.w, y: cy(n) });
const left = (n: NodeSpec) => ({ x: n.x, y: cy(n) });

const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));

interface EdgeSpec {
  d: string;
  label?: string;
  labelX?: number;
  labelY?: number;
  conditional?: boolean;
  dimmed?: boolean;
}

function buildEdges(waitingForHuman: boolean): EdgeSpec[] {
  const plan = byId.plan_research;
  const gather = byId.gather_sources;
  const draft = byId.draft_brief;
  const critique = byId.critique_brief;
  const finalize = byId.finalize_brief;
  const human = byId.human_approval;

  const line = (a: { x: number; y: number }, b: { x: number; y: number }) =>
    `M${a.x},${a.y} L${b.x},${b.y}`;

  return [
    // START pill right edge is x=44; END pill left edge is x=925.
    { d: line({ x: 44, y: START.y }, left(plan)) },
    { d: line(right(plan), left(gather)) },
    { d: line(right(gather), left(draft)) },
    { d: line(right(draft), left(critique)) },
    {
      // critique -> finalize (HITL disabled path)
      d: line(right(critique), left(finalize)),
      label: "hitl off",
      labelX: cx(critique) + 40,
      labelY: cy(critique) - 8,
      conditional: true,
      dimmed: waitingForHuman,
    },
    {
      // critique -> human_approval (interrupt)
      d: `M${cx(critique)},${critique.y + H} L${cx(human)},${human.y}`,
      label: "hitl",
      labelX: cx(critique) + 8,
      labelY: (critique.y + H + human.y) / 2,
      conditional: true,
    },
    {
      // critique -> draft revision loop (arches over the top)
      d: `M${cx(critique)},${critique.y} C${cx(critique)},${critique.y - 46} ${cx(draft)},${draft.y - 46} ${cx(draft)},${draft.y}`,
      label: "revise loop",
      labelX: (cx(draft) + cx(critique)) / 2,
      labelY: critique.y - 52,
      conditional: true,
    },
    {
      // human -> draft (revise decision): sweeps below the nodes
      d: `M${cx(human)},${human.y} C${cx(human)},${human.y + 60} ${cx(draft)},${draft.y + H + 60} ${cx(draft)},${draft.y + H}`,
      label: "revise",
      labelX: (cx(human) + cx(draft)) / 2 - 30,
      labelY: human.y + 62,
      conditional: true,
    },
    {
      // human -> finalize (approve/edit): diagonal right-down
      d: `M${right(human).x},${right(human).y} C${right(human).x + 55},${right(human).y} ${cx(finalize)},${finalize.y + H + 40} ${cx(finalize)},${finalize.y + H}`,
      label: "approve/edit",
      labelX: 745,
      labelY: 190,
      conditional: true,
      dimmed: waitingForHuman,
    },
    { d: line(right(finalize), { x: 925, y: END.y }) },
  ];
}

interface Props {
  /** Node currently executing (from latest step_started data.node). */
  activeNode?: string | null;
  /** Nodes that have completed at least once. */
  completedNodes?: ReadonlySet<string>;
  /** True while the graph is paused at the human_approval interrupt. */
  waitingForHuman?: boolean;
}

export function LangGraphDiagram({
  activeNode,
  completedNodes,
  waitingForHuman = false,
}: Props) {
  const edges = buildEdges(waitingForHuman);

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
      <div className="mb-1 flex items-center justify-between px-1">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
          LangGraph Pipeline
        </span>
        <div className="flex items-center gap-3 text-[10px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-400" /> active
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full border border-emerald-500 bg-emerald-500/30" />{" "}
            done
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="node-waiting h-2 w-2 rounded-full bg-amber-400" />{" "}
            waiting
          </span>
        </div>
      </div>
      <svg
        viewBox="0 0 980 320"
        className="w-full"
        role="img"
        aria-label="LangGraph research brief pipeline diagram"
      >
        <defs>
          <marker
            id="lg-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path d="M0,0 L8,4 L0,8 z" fill="#475569" />
          </marker>
          <marker
            id="lg-arrow-cond"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path d="M0,0 L8,4 L0,8 z" fill="#d97706" />
          </marker>
        </defs>

        {/* edges */}
        {edges.map((e, i) => (
          <g key={i} opacity={e.dimmed ? 0.25 : 1}>
            <path
              d={e.d}
              fill="none"
              stroke={e.conditional ? "#b45309" : "#475569"}
              strokeWidth={e.conditional ? 1.4 : 1.6}
              strokeDasharray={e.conditional ? "5 4" : undefined}
              markerEnd={`url(#${e.conditional ? "lg-arrow-cond" : "lg-arrow"})`}
            />
            {e.label && (
              <text
                x={e.labelX}
                y={e.labelY}
                fontSize="9"
                fill="#92400e"
                textAnchor="middle"
                style={{ paintOrder: "stroke", stroke: "#020617", strokeWidth: 3 }}
              >
                {e.label}
              </text>
            )}
          </g>
        ))}

        {/* START / END pills */}
        <g>
          <rect
            x={START.x - 26}
            y={START.y - 11}
            width="52"
            height="22"
            rx="11"
            fill="#1e293b"
            stroke="#475569"
          />
          <text
            x={START.x}
            y={START.y + 4}
            fontSize="10"
            fontWeight="600"
            fill="#94a3b8"
            textAnchor="middle"
            fontFamily="ui-monospace, monospace"
          >
            START
          </text>
          <rect
            x={END.x - 20}
            y={END.y - 11}
            width="40"
            height="22"
            rx="11"
            fill="#1e293b"
            stroke="#475569"
          />
          <text
            x={END.x}
            y={END.y + 4}
            fontSize="10"
            fontWeight="600"
            fill="#94a3b8"
            textAnchor="middle"
            fontFamily="ui-monospace, monospace"
          >
            END
          </text>
        </g>

        {/* nodes */}
        {NODES.map((n) => {
          const isActive = activeNode === n.id;
          const isDone = completedNodes?.has(n.id) ?? false;
          const isWaiting = n.id === "human_approval" && waitingForHuman;
          const stroke = isWaiting
            ? "#f59e0b"
            : isActive
              ? "#34d399"
              : isDone
                ? "#059669"
                : "#334155";
          return (
            <g key={n.id}>
              <rect
                x={n.x}
                y={n.y}
                width={n.w}
                height={n.h}
                rx="10"
                fill={isActive || isWaiting ? "#052e22" : "#0f172a"}
                stroke={stroke}
                strokeWidth={isActive || isWaiting ? 2 : 1.2}
                className={isActive || isWaiting ? "animate-pulse" : undefined}
              />
              <text
                x={cx(n)}
                y={cy(n) + 4}
                fontSize="11"
                fontWeight={isActive || isWaiting ? 700 : 500}
                fill={isWaiting ? "#fcd34d" : isActive ? "#6ee7b7" : "#cbd5e1"}
                textAnchor="middle"
                fontFamily="ui-monospace, monospace"
              >
                {n.id}
              </text>
              {isDone && !isActive && (
                <g transform={`translate(${n.x + n.w - 4}, ${n.y + 4})`}>
                  <circle r="7" fill="#065f46" stroke="#34d399" strokeWidth="1" />
                  <path
                    d="M-3,0 L-1,2.5 L3.5,-2.5"
                    fill="none"
                    stroke="#a7f3d0"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </g>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
