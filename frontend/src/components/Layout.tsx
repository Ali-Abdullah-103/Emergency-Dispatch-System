import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import type { ConnectionStatus } from "../api/useEvents";
import { useFleet, useHealth, useIncidents, usePending } from "../api/queries";
import {
  CodeIcon,
  CpuIcon,
  MapPinIcon,
  MenuIcon,
  RadioIcon,
  ShieldPulseIcon,
  TruckIcon,
} from "./Icons";

interface LayoutProps {
  wsStatus: ConnectionStatus;
  children: ReactNode;
}

const NAV_ITEMS = [
  {
    to: "/",
    label: "Dispatch console",
    section: "Operations",
    end: true,
    icon: RadioIcon,
  },
  {
    to: "/map",
    label: "Live map",
    section: "Operations",
    end: false,
    icon: MapPinIcon,
  },
  {
    to: "/fleet",
    label: "Fleet & queue",
    section: "Operations",
    end: false,
    icon: TruckIcon,
  },
  {
    to: "/rules",
    label: "Rules lab",
    section: "Labs",
    end: false,
    icon: CodeIcon,
  },
  {
    to: "/concurrency",
    label: "Concurrency lab",
    section: "Labs",
    end: false,
    icon: CpuIcon,
  },
];

const WS_DOT: Record<ConnectionStatus, string> = {
  open: "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.75)]",
  connecting: "bg-amber-400 animate-pulse",
  closed: "bg-slate-500",
};

const WS_LABEL: Record<ConnectionStatus, string> = {
  open: "Live feed connected",
  connecting: "Connecting feed…",
  closed: "Feed disconnected",
};

export function Layout({ wsStatus, children }: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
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

  const closeMobile = () => setMobileOpen(false);

  return (
    <div className="flex min-h-screen flex-col bg-slate-100/80 text-slate-900 lg:flex-row">
      {/* Mobile Header */}
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-950 px-4 py-3 text-white lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 text-white shadow-sm">
            <ShieldPulseIcon className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold tracking-tight">
            Emergency Dispatch
          </span>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen((o) => !o)}
          aria-label="Toggle navigation"
          className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <MenuIcon className="h-5 w-5" />
        </button>
      </div>

      {/* Dark Navy Command Sidebar */}
      <aside
        className={`${
          mobileOpen ? "flex" : "hidden"
        } w-full shrink-0 flex-col border-b border-slate-800 bg-gradient-to-b from-slate-950 via-slate-950 to-slate-900 text-slate-200 lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-68 lg:border-r lg:border-b-0`}
      >
        <div className="hidden border-b border-slate-800/90 px-5 py-5 lg:block">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-indigo-600 text-white shadow-md shadow-blue-950/50 ring-1 ring-white/15">
              <ShieldPulseIcon className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">
                Emergency Dispatch
              </div>
              <div className="text-[11px] font-medium text-slate-400">
                EDL Command Console
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3.5 py-5" aria-label="Sidebar">
          <div className="px-2.5 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
            Operations
          </div>
          <ul className="space-y-1">
            {operations.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    onClick={closeMobile}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg border-l-2 px-3 py-2.5 text-sm transition-all ${
                        isActive
                          ? "border-blue-400 bg-blue-500/15 font-medium text-white shadow-xs"
                          : "border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-100"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                </li>
              );
            })}
          </ul>

          <div className="mt-6 px-2.5 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
            Engineering Labs
          </div>
          <ul className="space-y-1">
            {analysis.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    onClick={closeMobile}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg border-l-2 px-3 py-2.5 text-sm transition-all ${
                        isActive
                          ? "border-blue-400 bg-blue-500/15 font-medium text-white shadow-xs"
                          : "border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-100"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>

        {/* Live Telemetry Dock */}
        <div className="border-t border-slate-800/90 bg-slate-900/70 px-4 py-4">
          <div className="mb-2.5 text-[10px] font-semibold uppercase tracking-widest text-slate-400">
            Live Telemetry
          </div>
          <dl className="space-y-2 text-xs">
            <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-2.5 py-1.5">
              <dt className="text-slate-300">Units available</dt>
              <dd
                data-testid="counter-available"
                className="tabular-nums rounded-md border border-emerald-500/30 bg-emerald-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-300"
              >
                {availableUnits}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-2.5 py-1.5">
              <dt className="text-slate-300">Active incidents</dt>
              <dd
                data-testid="counter-active"
                className="tabular-nums rounded-md border border-red-500/30 bg-red-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-red-300"
              >
                {activeIncidents}
              </dd>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-white/[0.04] px-2.5 py-1.5">
              <dt className="text-slate-300">Pending queue</dt>
              <dd
                data-testid="counter-pending"
                className="tabular-nums rounded-md border border-amber-500/30 bg-amber-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-amber-300"
              >
                {pendingCount}
              </dd>
            </div>
          </dl>

          <div className="mt-4 flex items-center gap-2 border-t border-slate-800 pt-3 text-xs text-slate-300">
            <span className={`h-2 w-2 rounded-full ${WS_DOT[wsStatus]}`} />
            <span>{WS_LABEL[wsStatus]}</span>
          </div>
          {health ? (
            <div className="mt-1.5 font-mono text-[11px] text-slate-500">
              {health.rules_loaded} rules · parser: {health.parser_default}
            </div>
          ) : null}
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-5 py-6 sm:px-8 sm:py-7">
          {children}
        </div>
      </main>
    </div>
  );
}
