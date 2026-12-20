interface StatusBadgeProps {
  status: string;
  label?: string;
}

const STYLES: Record<string, string> = {
  available: "bg-emerald-50 text-emerald-700 border-emerald-200",
  assigned: "bg-red-50 text-red-700 border-red-200",
  out_of_service: "bg-slate-100 text-slate-600 border-slate-300",
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  shortfall: "bg-amber-50 text-amber-800 border-amber-200",
  active: "bg-red-50 text-red-700 border-red-200",
  closed: "bg-slate-100 text-slate-600 border-slate-200",
};

const LABELS: Record<string, string> = {
  available: "Available",
  assigned: "Assigned",
  out_of_service: "Out of service",
  pending: "Pending",
  shortfall: "Shortfall",
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const cls =
    STYLES[status] ?? "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${cls}`}
    >
      {label ?? LABELS[status] ?? status}
    </span>
  );
}
