import { useFleet, useHospitals, useIncidents } from "../api/queries";
import { MapView } from "../components/MapView";

export function LiveMapPage() {
  const { data: fleet = [], isLoading: fleetLoading } = useFleet();
  const { data: hospitals = [] } = useHospitals();
  const { data: incidents = [] } = useIncidents();

  const available = fleet.filter((u) => u.status === "available").length;
  const assigned = fleet.filter((u) => u.status === "assigned").length;
  const activeIncidents = incidents.filter(
    (inc) => inc.assigned_units.length > 0,
  ).length;
  const freeBeds = hospitals.reduce((acc, h) => acc + h.beds_available, 0);

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Live map
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Real-time Islamabad &amp; Rawalpindi fleet movement, road routing,
            stations, and hospital bed availability.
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
              Deployed
            </div>
            <div className="tabular-nums text-lg font-bold text-red-700">
              {assigned}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Incidents
            </div>
            <div className="tabular-nums text-lg font-bold text-slate-900">
              {activeIncidents}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 shadow-2xs">
            <div className="text-[11px] font-medium text-slate-500">
              Free beds
            </div>
            <div className="tabular-nums text-lg font-bold text-teal-700">
              {freeBeds}
            </div>
          </div>
        </div>
      </header>

      {fleetLoading ? (
        <div className="rounded-xl border border-slate-200 bg-white px-5 py-16 text-center text-sm text-slate-500 shadow-sm">
          Loading fleet coordinates…
        </div>
      ) : (
        <MapView units={fleet} hospitals={hospitals} incidents={incidents} />
      )}
    </div>
  );
}
