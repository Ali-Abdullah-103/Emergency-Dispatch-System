import { useFleet, useHospitals, useIncidents } from "../api/queries";
import { MapView } from "../components/MapView";

export function LiveMapPage() {
  const { data: fleet = [], isLoading: fleetLoading } = useFleet();
  const { data: hospitals = [] } = useHospitals();
  const { data: incidents = [] } = useIncidents();

  const available = fleet.filter((u) => u.status === "available").length;
  const assigned = fleet.filter((u) => u.status === "assigned").length;
  const freeBeds = hospitals.reduce((acc, h) => acc + h.beds_available, 0);

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Live map</h1>
          <p className="mt-1 text-sm text-slate-500">
            Stations, hospitals, unit status, and active dispatch lines updated
            via WebSocket.
          </p>
        </div>
        <div className="flex gap-3 text-xs">
          <div className="rounded border border-slate-200 bg-white px-3 py-1.5">
            <span className="text-slate-500">Available: </span>
            <span className="tabular-nums font-semibold text-emerald-700">
              {available}
            </span>
          </div>
          <div className="rounded border border-slate-200 bg-white px-3 py-1.5">
            <span className="text-slate-500">Assigned: </span>
            <span className="tabular-nums font-semibold text-red-700">
              {assigned}
            </span>
          </div>
          <div className="rounded border border-slate-200 bg-white px-3 py-1.5">
            <span className="text-slate-500">Free beds: </span>
            <span className="tabular-nums font-semibold text-teal-700">
              {freeBeds}
            </span>
          </div>
        </div>
      </header>

      {fleetLoading ? (
        <div className="rounded-md border border-slate-200 bg-white px-5 py-12 text-center text-sm text-slate-500">
          Loading fleet coordinates…
        </div>
      ) : (
        <MapView units={fleet} hospitals={hospitals} incidents={incidents} />
      )}
    </div>
  );
}
