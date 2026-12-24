import type { PendingRequest } from "../api/client";
import type { ServedFlash } from "../api/useEvents";
import { StatusBadge } from "./StatusBadge";

interface PendingQueueProps {
  requests: PendingRequest[];
  servedFlashes: ServedFlash[];
}

export function PendingQueue({ requests, servedFlashes }: PendingQueueProps) {
  const flashedIds = new Set(servedFlashes.map((f) => f.requestId));

  return (
    <section
      className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm"
      aria-label="Pending FCFS queue"
    >
      <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Pending FCFS queue ({requests.length})
          </h2>
          <p className="text-xs text-slate-500">
            Unmet unit requests ordered oldest first. Freed units serve the top
            matching row first.
          </p>
        </div>
        {requests.length > 0 ? <StatusBadge status="pending" /> : null}
      </div>

      {servedFlashes.length > 0 ? (
        <div
          className="animate-served-flash border-b border-amber-200 bg-amber-50 px-5 py-2.5 text-xs font-medium text-amber-900"
          data-testid="served-flash"
        >
          Served recently:{" "}
          {servedFlashes
            .slice(0, 2)
            .map(
              (f) =>
                `request #${f.requestId} (${f.incidentId}) ← ${f.unit}` +
                (f.remaining === 0 ? " (completed)" : ` (${f.remaining} left)`),
            )
            .join(" · ")}
        </div>
      ) : null}

      {requests.length === 0 ? (
        <div className="px-5 py-7 text-center text-sm text-slate-500">
          No pending unit requests.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table
            className="w-full text-left text-sm"
            data-testid="pending-table"
          >
            <thead className="border-b border-slate-200 bg-slate-50/80 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Req #</th>
                <th className="px-4 py-2.5">Incident</th>
                <th className="px-4 py-2.5">Need</th>
                <th className="px-4 py-2.5">Remaining</th>
                <th className="px-4 py-2.5">Max radius</th>
                <th className="px-4 py-2.5">Queued at</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {requests.map((req) => (
                <tr
                  key={req.id}
                  className={
                    flashedIds.has(req.id)
                      ? "animate-served-flash"
                      : "transition-colors hover:bg-slate-50/80"
                  }
                >
                  <td className="tabular-nums font-mono px-4 py-2.5 font-medium text-slate-900">
                    {req.id}
                  </td>
                  <td className="tabular-nums font-mono px-4 py-2.5 text-slate-700">
                    {req.incident_id}
                  </td>
                  <td className="px-4 py-2.5 text-slate-700">
                    {req.kind}
                    {req.capability ? ` [${req.capability}]` : ""}
                  </td>
                  <td className="tabular-nums px-4 py-2.5 font-semibold text-amber-800">
                    {req.count_remaining}
                  </td>
                  <td className="tabular-nums px-4 py-2.5 text-slate-600">
                    {req.max_radius_km} km
                  </td>
                  <td className="tabular-nums font-mono px-4 py-2.5 text-xs text-slate-500">
                    {req.created_at}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
