import { useState } from "react";
import { ApiError } from "../api/client";
import {
  useDischargeMutation,
  useFleet,
  useIncidents,
  usePending,
  useReleaseMutation,
} from "../api/queries";
import type { ServedFlash } from "../api/useEvents";
import { FleetTable } from "../components/FleetTable";
import { IncidentsPanel } from "../components/IncidentsPanel";
import { PendingQueue } from "../components/PendingQueue";

interface FleetQueuePageProps {
  servedFlashes: ServedFlash[];
}

export function FleetQueuePage({ servedFlashes }: FleetQueuePageProps) {
  const { data: fleet = [] } = useFleet();
  const { data: incidents = [] } = useIncidents();
  const { data: pending = [] } = usePending();
  const releaseMutation = useReleaseMutation();
  const dischargeMutation = useDischargeMutation();

  const [releasingId, setReleasingId] = useState<string | null>(null);
  const [dischargingId, setDischargingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const available = fleet.filter((u) => u.status === "available").length;
  const assigned = fleet.filter((u) => u.status === "assigned").length;
  const activeIncidents = incidents.filter(
    (inc) => inc.assigned_units.length > 0,
  ).length;

  const handleRelease = async (incidentId: string) => {
    setReleasingId(incidentId);
    setFeedback(null);
    try {
      const res = await releaseMutation.mutateAsync(incidentId);
      setFeedback(
        `Released ${res.released.length} unit(s) from ${res.incident_id}` +
          (res.served.length > 0
            ? `; served ${res.served.length} pending request(s) FCFS.`
            : "."),
      );
    } catch (err) {
      setFeedback(
        err instanceof ApiError ? err.detail : "Failed to release incident.",
      );
    } finally {
      setReleasingId(null);
    }
  };

  const handleDischarge = async (incidentId: string) => {
    setDischargingId(incidentId);
    setFeedback(null);
    try {
      const res = await dischargeMutation.mutateAsync(incidentId);
      setFeedback(
        res.discharged && res.bed
          ? `Discharged ${res.incident_id}: bed returned to ${res.bed.hospital_id} (${res.bed.unit}).`
          : `No active hospital bed held by ${res.incident_id}.`,
      );
    } catch (err) {
      setFeedback(
        err instanceof ApiError ? err.detail : "Failed to discharge patient.",
      );
    } finally {
      setDischargingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Fleet &amp; queue
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Inspect unit availability, release or discharge incidents, and
            monitor the pending FCFS queue.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Available
            </div>
            <div className="tabular-nums text-lg font-bold text-emerald-700">
              {available}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Assigned
            </div>
            <div className="tabular-nums text-lg font-bold text-red-700">
              {assigned}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Active calls
            </div>
            <div className="tabular-nums text-lg font-bold text-slate-900">
              {activeIncidents}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Pending FCFS
            </div>
            <div className="tabular-nums text-lg font-bold text-amber-700">
              {pending.length}
            </div>
          </div>
        </div>
      </header>

      <PendingQueue requests={pending} servedFlashes={servedFlashes} />
      <IncidentsPanel
        incidents={incidents}
        onRelease={handleRelease}
        onDischarge={handleDischarge}
        releasingId={releasingId}
        dischargingId={dischargingId}
        feedback={feedback}
      />
      <FleetTable units={fleet} />
    </div>
  );
}
