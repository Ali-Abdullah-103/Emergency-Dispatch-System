import type { RaceReport } from "../api/client";

interface RaceChartProps {
  history: RaceReport[];
}

export function RaceChart({ history }: RaceChartProps) {
  if (history.length === 0) {
    return null;
  }

  const width = 640;
  const height = 220;
  const padLeft = 40;
  const padRight = 16;
  const padTop = 16;
  const padBottom = 38;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const maxVal = Math.max(
    1,
    ...history.map((r) => Math.max(r.double_assignments, r.shortfalls)),
  );
  const ticks = [0, Math.ceil(maxVal / 2), maxVal];
  const groupW = plotW / history.length;
  const barW = Math.min(26, Math.max(6, groupW * 0.32));

  return (
    <div className="space-y-2" data-testid="race-chart">
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-red-600" />
          Double assignments
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" />
          Shortfalls
        </span>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full rounded border border-slate-200 bg-slate-50/60"
        role="img"
        aria-label="Race lab history chart"
      >
        {ticks.map((tick) => {
          const y = padTop + plotH - (tick / maxVal) * plotH;
          return (
            <g key={tick}>
              <line
                x1={padLeft}
                x2={width - padRight}
                y1={y}
                y2={y}
                stroke="#e2e8f0"
                strokeWidth="1"
              />
              <text
                x={padLeft - 6}
                y={y + 4}
                textAnchor="end"
                fontSize="10"
                fill="#64748b"
              >
                {tick}
              </text>
            </g>
          );
        })}

        {history.map((run, idx) => {
          const cx = padLeft + idx * groupW + groupW / 2;
          const dblH = (run.double_assignments / maxVal) * plotH;
          const shfH = (run.shortfalls / maxVal) * plotH;
          const dblY = padTop + plotH - dblH;
          const shfY = padTop + plotH - shfH;
          const label = `#${idx + 1} (${run.executor[0] ?? "?"})`;
          return (
            <g key={idx} data-testid={`chart-run-${idx + 1}`}>
              <rect
                x={cx - barW - 1}
                y={dblY}
                width={barW}
                height={Math.max(run.double_assignments > 0 ? 2 : 0, dblH)}
                fill="#dc2626"
                rx="1"
              >
                <title>
                  {`Run #${idx + 1} (${run.executor}, ${run.model}): ${run.double_assignments} double assignment(s)`}
                </title>
              </rect>
              <rect
                x={cx + 1}
                y={shfY}
                width={barW}
                height={Math.max(run.shortfalls > 0 ? 2 : 0, shfH)}
                fill="#f59e0b"
                rx="1"
              >
                <title>
                  {`Run #${idx + 1} (${run.executor}, ${run.model}): ${run.shortfalls} shortfall(s)`}
                </title>
              </rect>
              <text
                x={cx}
                y={height - 14}
                textAnchor="middle"
                fontSize="10"
                fill="#475569"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
