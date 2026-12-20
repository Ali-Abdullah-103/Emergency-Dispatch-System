import type { DispatchResult } from "../api/client";
import { StatusBadge } from "./StatusBadge";

interface ResultPanelProps {
  result: DispatchResult;
  rulePriorities: Record<string, number>;
}

export function ResultPanel({ result, rulePriorities }: ResultPanelProps) {
  return (
    <section
      className="rounded-md border border-slate-200 bg-white p-5"
      aria-label="Dispatch result"
      data-testid="dispatch-result"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Dispatch result:{" "}
            <span className="tabular-nums font-mono text-brand-700">
              {result.incident_id}
            </span>
          </h2>
          <p className="text-xs text-slate-500">
            Search radius: {result.plan.radius_km} km
            {result.plan.fallback_km
              ? ` (fallback ${result.plan.fallback_km} km${result.escalated ? ", used" : ""})`
              : ""}
          </p>
        </div>
        {result.shortfalls.length > 0 || result.hospital_shortfall ? (
          <StatusBadge status="shortfall" label="Shortfall queued" />
        ) : (
          <StatusBadge status="available" label="Fully assigned" />
        )}
      </div>

      <div className="space-y-4">
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Rules fired
          </h3>
          {result.plan.fired_rules.length === 0 ? (
            <p className="text-sm text-slate-500">No rules fired.</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {result.plan.fired_rules.map((name) => {
                const prio = rulePriorities[name];
                return (
                  <span
                    key={name}
                    className="inline-flex items-center gap-1.5 rounded border border-brand-100 bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-800"
                  >
                    <span className="font-mono">{name}</span>
                    {prio !== undefined ? (
                      <span className="tabular-nums rounded bg-white px-1 text-[10px] text-slate-600">
                        p={prio}
                      </span>
                    ) : null}
                  </span>
                );
              })}
            </div>
          )}
        </div>

        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Assigned units ({result.assignments.length})
          </h3>
          {result.assignments.length === 0 ? (
            <p className="text-sm text-slate-500">No units assigned.</p>
          ) : (
            <div className="overflow-x-auto rounded border border-slate-200">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Unit</th>
                    <th className="px-3 py-2">Kind</th>
                    <th className="px-3 py-2">Capability</th>
                    <th className="px-3 py-2">Station</th>
                    <th className="px-3 py-2 text-right">Distance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.assignments.map((a) => (
                    <tr key={a.resource_id}>
                      <td className="tabular-nums font-mono px-3 py-2 font-medium text-slate-900">
                        {a.resource_id}
                      </td>
                      <td className="px-3 py-2 text-slate-700">{a.kind}</td>
                      <td className="px-3 py-2 text-slate-600">
                        {a.capability ?? "any"}
                      </td>
                      <td className="px-3 py-2 text-slate-600">{a.station}</td>
                      <td className="tabular-nums px-3 py-2 text-right text-slate-700">
                        {a.distance_km.toFixed(1)} km
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {result.hospital ? (
          <div className="rounded border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm">
            <span className="font-semibold text-slate-700">Hospital: </span>
            <span className="text-slate-900">{result.hospital.name}</span>{" "}
            <span className="text-slate-500">
              ({result.hospital.unit}, {result.hospital.distance_km.toFixed(1)}{" "}
              km)
            </span>
          </div>
        ) : null}

        {result.shortfalls.length > 0 || result.hospital_shortfall ? (
          <div className="rounded border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <div className="font-semibold">Shortfalls</div>
            <ul className="mt-1 list-inside list-disc space-y-0.5">
              {result.shortfalls.map((s, i) => (
                <li key={i}>{s.text} (queued for FCFS release)</li>
              ))}
              {result.hospital_shortfall ? (
                <li>{result.hospital_shortfall}</li>
              ) : null}
            </ul>
          </div>
        ) : null}

        {result.notifications.length > 0 ? (
          <div>
            <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Notifications
            </h3>
            <ul className="space-y-1 text-xs text-slate-600">
              {result.notifications.map((n, i) => (
                <li
                  key={i}
                  className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono"
                >
                  {n}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </section>
  );
}
