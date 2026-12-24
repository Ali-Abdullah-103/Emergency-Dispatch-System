interface StatusBadgeProps {
  status: string;
  label?: string;
}

const STYLES: Record<string, { pill: string; dot: string }> = {
  available: {
    pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
    dot: "bg-emerald-500",
  },
  assigned: {
    pill: "bg-red-50 text-red-700 border-red-200",
    dot: "bg-red-500",
  },
  out_of_service: {
    pill: "bg-slate-100 text-slate-600 border-slate-300",
    dot: "bg-slate-400",
  },
  pending: {
    pill: "bg-amber-50 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
  },
  shortfall: {
    pill: "bg-amber-50 text-amber-800 border-amber-200",
    dot: "bg-amber-500",
  },
  active: {
    pill: "bg-red-50 text-red-700 border-red-200",
    dot: "bg-red-500",
  },
  closed: {
    pill: "bg-slate-100 text-slate-600 border-slate-200",
    dot: "bg-slate-400",
  },
};

const LABELS: Record<string, string> = {
  available: "Available",
  assigned: "Assigned",
  out_of_service: "Out of service",
  pending: "Pending",
  shortfall: "Shortfall",
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const style = STYLES[status] ?? {
    pill: "bg-slate-100 text-slate-700 border-slate-200",
    dot: "bg-slate-400",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.pill}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
      {label ?? LABELS[status] ?? status}
    </span>
  );
}
