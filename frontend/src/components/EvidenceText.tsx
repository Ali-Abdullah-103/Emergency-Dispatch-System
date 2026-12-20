import type { Evidence } from "../api/client";

interface EvidenceTextProps {
  text: string;
  evidence: Evidence[];
}

interface Segment {
  text: string;
  ev?: Evidence;
}

const FIELD_STYLE: Record<string, string> = {
  type: "bg-brand-100 border-brand-600/30 text-brand-800",
  location: "bg-emerald-50 border-emerald-300 text-emerald-900",
  injured: "bg-amber-50 border-amber-300 text-amber-900",
  floors: "bg-slate-100 border-slate-300 text-slate-800",
  trapped: "bg-red-50 border-red-200 text-red-900",
  armed: "bg-red-50 border-red-200 text-red-900",
  hazmat: "bg-amber-50 border-amber-300 text-amber-900",
};

function formatValue(value: unknown): string {
  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }
  return String(value);
}

export function EvidenceText({ text, evidence }: EvidenceTextProps) {
  const valid = [...evidence]
    .filter((ev) => ev.start >= 0 && ev.end <= text.length && ev.start < ev.end)
    .sort((a, b) => a.start - b.start || b.end - a.end);

  const segments: Segment[] = [];
  let cursor = 0;
  for (const ev of valid) {
    if (ev.start < cursor) {
      continue;
    }
    if (ev.start > cursor) {
      segments.push({ text: text.slice(cursor, ev.start) });
    }
    segments.push({ text: text.slice(ev.start, ev.end), ev });
    cursor = ev.end;
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor) });
  }

  return (
    <div
      className="rounded border border-slate-200 bg-slate-50 px-4 py-3 text-sm leading-7 text-slate-800"
      data-testid="evidence-text"
    >
      {segments.map((seg, idx) => {
        if (!seg.ev) {
          return <span key={idx}>{seg.text}</span>;
        }
        const style =
          FIELD_STYLE[seg.ev.field] ??
          "bg-brand-50 border-brand-600/20 text-brand-800";
        const tooltip = `${seg.ev.field} = ${formatValue(seg.ev.value)}`;
        return (
          <mark
            key={idx}
            title={tooltip}
            data-tooltip={tooltip}
            aria-label={`${seg.text} (${tooltip})`}
            className={`group relative mx-0.5 inline-block cursor-help rounded border px-1 py-0.5 font-medium after:pointer-events-none after:absolute after:bottom-full after:left-1/2 after:z-10 after:mb-1 after:hidden after:-translate-x-1/2 after:whitespace-nowrap after:rounded after:bg-slate-900 after:px-2 after:py-1 after:text-[11px] after:font-normal after:text-white after:shadow after:content-[attr(data-tooltip)] hover:after:block ${style}`}
          >
            {seg.text}
          </mark>
        );
      })}
    </div>
  );
}
