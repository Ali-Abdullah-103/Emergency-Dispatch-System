import { useMemo, useState } from "react";
import type { Unit } from "../api/client";
import { StatusBadge } from "./StatusBadge";

interface FleetTableProps {
  units: Unit[];
}

export function FleetTable({ units }: FleetTableProps) {
  const [kindFilter, setKindFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  const filtered = useMemo(
    () =>
      units.filter(
        (u) =>
          (kindFilter === "all" || u.kind === kindFilter) &&
          (statusFilter === "all" || u.status === statusFilter),
      ),
    [units, kindFilter, statusFilter],
  );

  return (
    <section
      className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm"
      aria-label="Fleet units"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Fleet ({filtered.length} / {units.length})
          </h2>
          <p className="text-xs text-slate-500">
            Real-time status of all ambulances, fire trucks, and police units.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs text-slate-600">
            <span className="sr-only">Filter by kind</span>
            <select
              aria-label="Filter by kind"
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs shadow-2xs focus:border-brand-600 focus:outline-none"
            >
              <option value="all">All kinds</option>
              <option value="ambulance">Ambulance</option>
              <option value="fire_truck">Fire truck</option>
              <option value="police_unit">Police unit</option>
            </select>
          </label>
          <label className="text-xs text-slate-600">
            <span className="sr-only">Filter by status</span>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs shadow-2xs focus:border-brand-600 focus:outline-none"
            >
              <option value="all">All statuses</option>
              <option value="available">Available</option>
              <option value="assigned">Assigned</option>
              <option value="out_of_service">Out of service</option>
            </select>
          </label>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm" data-testid="fleet-table">
          <thead className="border-b border-slate-200 bg-slate-50/80 text-xs font-semibold uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-4 py-2.5">ID</th>
              <th className="px-4 py-2.5">Kind</th>
              <th className="px-4 py-2.5">Capabilities</th>
              <th className="px-4 py-2.5">Station</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Incident</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {filtered.map((unit) => (
              <tr
                key={unit.id}
                data-testid={`unit-row-${unit.id}`}
                className="transition-colors hover:bg-slate-50/80"
              >
                <td className="tabular-nums font-mono px-4 py-2.5 font-semibold text-slate-900">
                  {unit.id}
                </td>
                <td className="px-4 py-2.5 text-slate-700">{unit.kind}</td>
                <td className="px-4 py-2.5 text-slate-600">
                  {unit.capabilities.join(", ")}
                </td>
                <td className="px-4 py-2.5 text-slate-600">{unit.station}</td>
                <td className="px-4 py-2.5">
                  <StatusBadge status={unit.status} />
                </td>
                <td className="tabular-nums font-mono px-4 py-2.5 text-xs text-slate-600">
                  {unit.incident_id ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
