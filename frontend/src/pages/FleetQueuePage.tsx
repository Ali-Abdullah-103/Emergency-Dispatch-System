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
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">Fleet & queue</h1>
        <p className="mt-1 text-sm text-slate-500">
          Inspect unit availability, release or discharge incidents, and monitor
          the pending FCFS queue.
        </p>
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
