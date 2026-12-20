import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import type { ConnectionStatus } from "../api/useEvents";
import { useFleet, useHealth, useIncidents, usePending } from "../api/queries";

interface LayoutProps {
  wsStatus: ConnectionStatus;
  children: ReactNode;
}

const NAV_ITEMS = [
  { to: "/", label: "Dispatch console", section: "Operations", end: true },
  { to: "/map", label: "Live map", section: "Operations", end: false },
  { to: "/fleet", label: "Fleet & queue", section: "Operations", end: false },
  { to: "/rules", label: "Rules lab", section: "Analysis (M9)", end: false },
  {
    to: "/concurrency",
    label: "Concurrency lab",
    section: "Analysis (M9)",
    end: false,
  },
];

const WS_DOT: Record<ConnectionStatus, string> = {
  open: "bg-emerald-500",
  connecting: "bg-amber-400",
  closed: "bg-slate-400",
};

const WS_LABEL: Record<ConnectionStatus, string> = {
  open: "Live feed connected",
  connecting: "Connecting feed…",
  closed: "Feed disconnected",
};

export function Layout({ wsStatus, children }: LayoutProps) {
  const { data: fleet = [] } = useFleet();
  const { data: incidents = [] } = useIncidents();
  const { data: pending = [] } = usePending();
  const { data: health } = useHealth();

  const availableUnits = fleet.filter((u) => u.status === "available").length;
  const activeIncidents = incidents.filter(
    (inc) => inc.assigned_units.length > 0,
  ).length;
  const pendingCount = pending.length;

  const operations = NAV_ITEMS.filter((i) => i.section === "Operations");
  const analysis = NAV_ITEMS.filter((i) => i.section !== "Operations");

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-800">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded border border-brand-100 bg-brand-50 text-sm font-bold text-brand-700">
              EDL
            </div>
            <div>
              <div className="text-sm font-semibold leading-tight text-slate-900">
                Emergency Dispatch
              </div>
              <div className="text-xs text-slate-500">
                Rule Engine Console
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="Sidebar">
          <div className="px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Operations
          </div>
          <ul className="space-y-0.5">
            {operations.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `block rounded border-l-2 px-3 py-2 text-sm transition-colors ${
                      isActive
                        ? "border-brand-600 bg-brand-50 font-medium text-brand-700"
                        : "border-transparent text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>

          <div className="mt-5 px-2 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Labs (M9)
          </div>
          <ul className="space-y-0.5">
            {analysis.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  className={({ isActive }) =>
                    `flex items-center justify-between rounded border-l-2 px-3 py-2 text-sm transition-colors ${
                      isActive
                        ? "border-brand-600 bg-brand-50 font-medium text-brand-700"
                        : "border-transparent text-slate-400 hover:bg-slate-50 hover:text-slate-600"
                    }`
                  }
                >
                  <span>{item.label}</span>
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                    M9
                  </span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="border-t border-slate-200 bg-slate-50/70 px-4 py-4">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Live Status
          </div>
          <dl className="space-y-2 text-sm">
            <div className="flex items-center justify-between">
              <dt className="text-slate-600">Units available</dt>
              <dd
                data-testid="counter-available"
                className="tabular-nums rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700"
              >
                {availableUnits}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-600">Active incidents</dt>
              <dd
                data-testid="counter-active"
                className="tabular-nums rounded border border-red-200 bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-700"
              >
                {activeIncidents}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-600">Pending queue</dt>
              <dd
                data-testid="counter-pending"
                className="tabular-nums rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800"
              >
                {pendingCount}
              </dd>
            </div>
          </dl>

          <div className="mt-4 flex items-center gap-2 border-t border-slate-200 pt-3 text-xs text-slate-500">
            <span className={`h-2 w-2 rounded-full ${WS_DOT[wsStatus]}`} />
            <span>{WS_LABEL[wsStatus]}</span>
          </div>
          {health ? (
            <div className="mt-1 text-[11px] text-slate-400">
              {health.rules_loaded} rules · parser: {health.parser_default}
            </div>
          ) : null}
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-8 py-6">{children}</div>
      </main>
    </div>
  );
}
