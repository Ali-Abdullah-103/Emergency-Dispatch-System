import type { IncidentRecord } from "../api/client";
import { StatusBadge } from "./StatusBadge";

interface IncidentsPanelProps {
  incidents: IncidentRecord[];
  onRelease: (incidentId: string) => void;
  onDischarge: (incidentId: string) => void;
  releasingId: string | null;
  dischargingId: string | null;
  feedback: string | null;
}

export function IncidentsPanel({
  incidents,
  onRelease,
  onDischarge,
  releasingId,
  dischargingId,
  feedback,
}: IncidentsPanelProps) {
  return (
    <section
      className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm"
      aria-label="Active incidents"
    >
      <div className="border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
        <h2 className="text-sm font-semibold text-slate-900">
          Incidents ({incidents.length})
        </h2>
        <p className="text-xs text-slate-500">
          Release units to serve the pending FCFS queue, or discharge a patient
          to return their hospital bed.
        </p>
      </div>

      {feedback ? (
        <div className="border-b border-brand-100 bg-brand-50 px-5 py-2.5 text-xs font-medium text-brand-800">
          {feedback}
        </div>
      ) : null}

      {incidents.length === 0 ? (
        <div className="px-5 py-7 text-center text-sm text-slate-500">
          No incidents dispatched yet.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table
            className="w-full text-left text-sm"
            data-testid="incidents-table"
          >
            <thead className="border-b border-slate-200 bg-slate-50/80 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-2.5">ID</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Assigned units</th>
                <th className="px-4 py-2.5">Hospital</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {incidents.map((inc) => {
                const isActive = inc.assigned_units.length > 0;
                const hasActiveBed =
                  inc.hospital !== null && !inc.hospital.discharged;
                return (
                  <tr
                    key={inc.id}
                    data-testid={`incident-row-${inc.id}`}
                    className="transition-colors hover:bg-slate-50/80"
                  >
                    <td className="tabular-nums font-mono px-4 py-2.5 font-semibold text-slate-900">
                      {inc.id}
                    </td>
                    <td className="px-4 py-2.5 capitalize text-slate-700">
                      {String(inc.payload.type ?? "unknown")}
                    </td>
                    <td className="tabular-nums font-mono px-4 py-2.5 text-xs text-slate-600">
                      {inc.assigned_units.length > 0
                        ? inc.assigned_units.join(", ")
                        : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">
                      {inc.hospital
                        ? `${inc.hospital.hospital_id} (${inc.hospital.unit}${inc.hospital.discharged ? ", discharged" : ""})`
                        : "—"}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge
                        status={isActive ? "active" : "closed"}
                        label={isActive ? "Active" : "Released"}
                      />
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          onClick={() => onRelease(inc.id)}
                          disabled={!isActive || releasingId === inc.id}
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:border-brand-500 hover:text-brand-700 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          {releasingId === inc.id ? "Releasing…" : "Release"}
                        </button>
                        <button
                          type="button"
                          onClick={() => onDischarge(inc.id)}
                          disabled={!hasActiveBed || dischargingId === inc.id}
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:border-teal-600 hover:text-teal-700 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          {dischargingId === inc.id
                            ? "Discharging…"
                            : "Discharge"}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
