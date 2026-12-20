import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
} from "react-leaflet";
import type { Hospital, IncidentRecord, Unit } from "../api/client";

interface MapViewProps {
  units: Unit[];
  hospitals: Hospital[];
  incidents: IncidentRecord[];
}

const CENTER: [number, number] = [33.68, 73.05];

const UNIT_COLOR: Record<string, string> = {
  available: "#15803d",
  assigned: "#b91c1c",
  out_of_service: "#64748b",
};

interface StationPoint {
  name: string;
  lat: number;
  lon: number;
  total: number;
  available: number;
}

function groupStations(units: Unit[]): StationPoint[] {
  const map = new Map<string, StationPoint>();
  for (const unit of units) {
    const existing = map.get(unit.station);
    if (existing) {
      existing.total += 1;
      if (unit.status === "available") {
        existing.available += 1;
      }
    } else {
      map.set(unit.station, {
        name: unit.station,
        lat: unit.lat,
        lon: unit.lon,
        total: 1,
        available: unit.status === "available" ? 1 : 0,
      });
    }
  }
  return [...map.values()];
}

function incidentCoords(inc: IncidentRecord): [number, number] | null {
  const lat = Number(inc.payload.lat);
  const lon = Number(inc.payload.lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    return null;
  }
  return [lat, lon];
}

// Offset units clustered at the same station slightly so each dot is visible.
function unitPosition(unit: Unit, indexAtStation: number): [number, number] {
  const angle = indexAtStation * 1.1;
  const radius = 0.0022;
  return [
    unit.lat + Math.sin(angle) * radius,
    unit.lon + Math.cos(angle) * radius,
  ];
}

export function MapView({ units, hospitals, incidents }: MapViewProps) {
  const stations = groupStations(units);
  const stationCounters = new Map<string, number>();
  const unitPositions = new Map<string, [number, number]>();
  for (const unit of units) {
    const idx = stationCounters.get(unit.station) ?? 0;
    stationCounters.set(unit.station, idx + 1);
    unitPositions.set(unit.id, unitPosition(unit, idx));
  }

  const activeIncidents = incidents.filter(
    (inc) => inc.assigned_units.length > 0 && incidentCoords(inc) !== null,
  );

  return (
    <div className="overflow-hidden rounded-md border border-slate-200 bg-white">
      <div className="h-[540px] w-full">
        <MapContainer
          center={CENTER}
          zoom={12}
          className="h-full w-full"
          scrollWheelZoom
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {stations.map((st) => (
            <CircleMarker
              key={`st-${st.name}`}
              center={[st.lat, st.lon]}
              radius={11}
              pathOptions={{
                color: "#1e4f7a",
                fillColor: "#dce7f2",
                fillOpacity: 0.65,
                weight: 2,
              }}
            >
              <Popup>
                <div className="text-xs">
                  <div className="font-semibold">Station: {st.name}</div>
                  <div>
                    {st.available} / {st.total} units available
                  </div>
                </div>
              </Popup>
            </CircleMarker>
          ))}

          {hospitals.map((h) => (
            <CircleMarker
              key={h.id}
              center={[h.lat, h.lon]}
              radius={9}
              pathOptions={{
                color: "#0f766e",
                fillColor: "#ccfbf1",
                fillOpacity: 0.9,
                weight: 2,
              }}
            >
              <Popup>
                <div className="text-xs">
                  <div className="font-semibold">{h.name}</div>
                  <div>Free beds: {h.beds_available}</div>
                  <div>Units: {h.units.join(", ")}</div>
                </div>
              </Popup>
            </CircleMarker>
          ))}

          {activeIncidents.map((inc) => {
            const target = incidentCoords(inc);
            if (!target) {
              return null;
            }
            return inc.assigned_units.map((unitId) => {
              const from = unitPositions.get(unitId);
              if (!from) {
                return null;
              }
              return (
                <Polyline
                  key={`${inc.id}-${unitId}`}
                  positions={[from, target]}
                  pathOptions={{
                    color: "#b91c1c",
                    weight: 2,
                    dashArray: "5 5",
                    opacity: 0.75,
                  }}
                />
              );
            });
          })}

          {units.map((unit) => {
            const pos = unitPositions.get(unit.id) ?? [unit.lat, unit.lon];
            const color = UNIT_COLOR[unit.status] ?? "#64748b";
            return (
              <CircleMarker
                key={unit.id}
                center={pos}
                radius={5}
                pathOptions={{
                  color: "#ffffff",
                  fillColor: color,
                  fillOpacity: 0.95,
                  weight: 1.5,
                }}
              >
                <Popup>
                  <div className="text-xs">
                    <div className="font-mono font-semibold">{unit.id}</div>
                    <div>
                      {unit.kind} ({unit.capabilities.join(", ")})
                    </div>
                    <div>Station: {unit.station}</div>
                    <div>
                      Status: {unit.status}
                      {unit.incident_id ? ` -> ${unit.incident_id}` : ""}
                    </div>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}

          {activeIncidents.map((inc) => {
            const pos = incidentCoords(inc);
            if (!pos) {
              return null;
            }
            return (
              <CircleMarker
                key={inc.id}
                center={pos}
                radius={8}
                pathOptions={{
                  color: "#7f1d1d",
                  fillColor: "#ef4444",
                  fillOpacity: 0.95,
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="text-xs">
                    <div className="font-mono font-semibold">{inc.id}</div>
                    <div>Type: {String(inc.payload.type ?? "unknown")}</div>
                    <div>Assigned: {inc.assigned_units.join(", ")}</div>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>

      <div className="flex flex-wrap items-center gap-5 border-t border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-700" />
          Available unit
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-red-700" />
          Assigned unit / active incident
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-slate-500" />
          Out of service
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full border border-teal-700 bg-teal-100" />
          Hospital (free beds)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full border border-brand-600 bg-brand-100" />
          Station
        </span>
      </div>
    </div>
  );
}
