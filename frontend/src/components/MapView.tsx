import { useEffect, useMemo, useState } from "react";
import L from "leaflet";
import {
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import type { Hospital, IncidentRecord, Unit } from "../api/client";
import { PauseIcon, PlayIcon, ReplayIcon } from "./Icons";
import { type LatLng } from "../map/routing";
import {
  useUnitSimulation,
  type AnimatedUnit,
  type UnitPhase,
} from "../map/useUnitSimulation";

interface MapViewProps {
  units: Unit[];
  hospitals: Hospital[];
  incidents: IncidentRecord[];
}

const CENTER: LatLng = [33.685, 73.05];

const TILE_URLS = {
  clean: {
    url: "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>',
  },
  osm: {
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  },
} as const;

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

function incidentCoords(inc: IncidentRecord): LatLng | null {
  const lat = Number(inc.payload.lat);
  const lon = Number(inc.payload.lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    return null;
  }
  return [lat, lon];
}

function unitGlyphSvg(kind: string): string {
  if (kind === "ambulance") {
    return `<path d="M12 6v12M6 12h12" stroke="white" stroke-width="2.6" stroke-linecap="round"/>`;
  }
  if (kind === "fire_truck") {
    return `<path d="M12 4.5c2 2.4 4.5 4.7 4.5 8.1a4.5 4.5 0 1 1-9 0c0-1.6.7-3.1 1.7-4.4.2 1.2.9 2 1.8 2.2-.3-1.9.2-4.2 1-5.9Z" fill="white"/>`;
  }
  return `<path d="M12 4.5 18 7v4.5c0 3.7-2.6 6.8-6 8-3.4-1.2-6-4.3-6-8V7l6-2.5Z" fill="none" stroke="white" stroke-width="2.1" stroke-linejoin="round"/>`;
}

function unitVisualStyle(
  unit: Unit,
  phase: UnitPhase,
): { bg: string; ring: string; pulse: boolean } {
  if (unit.status === "out_of_service") {
    return { bg: "#64748b", ring: "rgba(100,116,139,0.28)", pulse: false };
  }
  if (phase === "en_route") {
    return { bg: "#dc2626", ring: "rgba(220,38,38,0.42)", pulse: true };
  }
  if (phase === "on_scene") {
    return { bg: "#b91c1c", ring: "rgba(185,28,28,0.28)", pulse: false };
  }
  if (phase === "returning") {
    return { bg: "#0284c7", ring: "rgba(2,132,199,0.35)", pulse: true };
  }
  return { bg: "#059669", ring: "rgba(5,150,105,0.25)", pulse: false };
}

const iconCache = new Map<string, L.DivIcon>();

function getUnitIcon(kind: string, status: string, phase: UnitPhase): L.DivIcon {
  const key = `unit:${kind}:${status}:${phase}`;
  const cached = iconCache.get(key);
  if (cached) {
    return cached;
  }

  const fakeUnit = { status } as Unit;
  const { bg, ring, pulse } = unitVisualStyle(fakeUnit, phase);
  const size = phase === "en_route" || phase === "returning" ? 28 : 22;

  const html = `
    <div style="position:relative;width:${size}px;height:${size}px;display:flex;align-items:center;justify-content:center;">
      ${pulse ? `<span class="edl-unit-ring" style="background:${ring};"></span>` : ""}
      <div style="position:relative;z-index:2;width:${size}px;height:${size}px;border-radius:9999px;background:${bg};border:2px solid #ffffff;box-shadow:0 2px 8px rgba(15,23,42,0.35);display:flex;align-items:center;justify-content:center;">
        <svg viewBox="0 0 24 24" width="${Math.round(size * 0.58)}" height="${Math.round(size * 0.58)}">
          ${unitGlyphSvg(kind)}
        </svg>
      </div>
    </div>
  `;

  const icon = L.divIcon({
    className: "edl-div-icon",
    html,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -size / 2],
  });
  iconCache.set(key, icon);
  return icon;
}

function getStationIcon(available: number, total: number): L.DivIcon {
  const key = `station:${available}/${total}`;
  const cached = iconCache.get(key);
  if (cached) {
    return cached;
  }
  const html = `
    <div style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:8px;background:#0f172a;border:2px solid #e2e8f0;color:#f8fafc;font-size:10px;font-weight:700;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;box-shadow:0 2px 8px rgba(15,23,42,0.28);">
      ${available}/${total}
    </div>
  `;
  const icon = L.divIcon({
    className: "edl-div-icon",
    html,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -14],
  });
  iconCache.set(key, icon);
  return icon;
}

function getHospitalIcon(): L.DivIcon {
  const key = "hospital";
  const cached = iconCache.get(key);
  if (cached) {
    return cached;
  }
  const html = `
    <div style="display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:7px;background:#0f766e;border:2px solid #ccfbf1;color:#ffffff;font-size:12px;font-weight:800;box-shadow:0 2px 6px rgba(15,118,110,0.35);">
      H
    </div>
  `;
  const icon = L.divIcon({
    className: "edl-div-icon",
    html,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    popupAnchor: [0, -12],
  });
  iconCache.set(key, icon);
  return icon;
}

function getIncidentIcon(): L.DivIcon {
  const key = "incident";
  const cached = iconCache.get(key);
  if (cached) {
    return cached;
  }
  const html = `
    <div style="position:relative;width:26px;height:26px;display:flex;align-items:center;justify-content:center;">
      <span class="edl-incident-ring"></span>
      <div style="position:relative;z-index:2;width:18px;height:18px;border-radius:9999px;background:#dc2626;border:2.5px solid #ffffff;box-shadow:0 0 0 2px rgba(220,38,38,0.45),0 2px 8px rgba(127,29,29,0.5);display:flex;align-items:center;justify-content:center;">
        <span style="width:5px;height:5px;border-radius:9999px;background:#ffffff;"></span>
      </div>
    </div>
  `;
  const icon = L.divIcon({
    className: "edl-div-icon",
    html,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -13],
  });
  iconCache.set(key, icon);
  return icon;
}

function phaseBadge(phase: UnitPhase): { label: string; cls: string } {
  switch (phase) {
    case "en_route":
      return {
        label: "En route",
        cls: "border-red-200 bg-red-50 text-red-700",
      };
    case "on_scene":
      return {
        label: "On scene",
        cls: "border-rose-200 bg-rose-50 text-rose-800",
      };
    case "returning":
      return {
        label: "Returning",
        cls: "border-sky-200 bg-sky-50 text-sky-700",
      };
    default:
      return {
        label: "At station",
        cls: "border-emerald-200 bg-emerald-50 text-emerald-700",
      };
  }
}

function CameraController({ focusTarget }: { focusTarget: LatLng | null }) {
  const map = useMap();
  useEffect(() => {
    if (focusTarget) {
      map.flyTo(focusTarget, 14, { duration: 0.7 });
    }
  }, [focusTarget, map]);
  return null;
}

export function MapView({ units, hospitals, incidents }: MapViewProps) {
  const [speed, setSpeed] = useState<number>(1);
  const [paused, setPaused] = useState<boolean>(false);
  const [useRoadRouting, setUseRoadRouting] = useState<boolean>(true);
  const [tileStyle, setTileStyle] = useState<"clean" | "osm">("clean");
  const [replayToken, setReplayToken] = useState<number>(0);
  const [focusTarget, setFocusTarget] = useState<LatLng | null>(null);

  const stations = useMemo(() => groupStations(units), [units]);
  const activeIncidents = useMemo(
    () =>
      incidents.filter(
        (inc) => inc.assigned_units.length > 0 && incidentCoords(inc) !== null,
      ),
    [incidents],
  );

  const animatedUnits = useUnitSimulation(units, incidents, {
    speed,
    paused,
    useRoadRouting,
    replayToken,
  });

  const activeMotions = useMemo(
    () => animatedUnits.filter((u) => u.phase !== "at_station"),
    [animatedUnits],
  );

  const enRouteCount = activeMotions.filter(
    (u) => u.phase === "en_route",
  ).length;
  const returningCount = activeMotions.filter(
    (u) => u.phase === "returning",
  ).length;
  const roadCount = activeMotions.filter(
    (u) => u.routeSource === "osrm",
  ).length;

  const tile = TILE_URLS[tileStyle];

  const handleReplay = () => {
    setPaused(false);
    setReplayToken((n) => n + 1);
  };

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm">
        {/* Map Simulation Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50/80 px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setPaused((p) => !p)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-700 shadow-2xs transition-colors hover:bg-slate-50"
            >
              {paused ? <PlayIcon /> : <PauseIcon />}
              {paused ? "Resume" : "Pause"}
            </button>

            <div
              className="inline-flex rounded-lg border border-slate-300 bg-slate-100/80 p-0.5"
              role="group"
              aria-label="Simulation speed"
            >
              {[1, 2, 4].map((mult) => (
                <button
                  key={mult}
                  type="button"
                  onClick={() => setSpeed(mult)}
                  className={`rounded-md px-2 py-1 font-mono font-medium transition-colors ${
                    speed === mult
                      ? "bg-white text-brand-700 shadow-2xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {mult}x
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={handleReplay}
              disabled={activeIncidents.length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium text-slate-700 shadow-2xs transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-45"
              title="Restart all active dispatched units from their stations"
            >
              <ReplayIcon />
              Replay routes
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex rounded-lg border border-slate-300 bg-slate-100/80 p-0.5"
              role="group"
              aria-label="Routing mode"
            >
              <button
                type="button"
                onClick={() => setUseRoadRouting(true)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  useRoadRouting
                    ? "bg-white text-brand-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Roads (OSRM)
              </button>
              <button
                type="button"
                onClick={() => setUseRoadRouting(false)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  !useRoadRouting
                    ? "bg-white text-brand-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Direct
              </button>
            </div>

            <div
              className="inline-flex rounded-lg border border-slate-300 bg-slate-100/80 p-0.5"
              role="group"
              aria-label="Map tiles"
            >
              <button
                type="button"
                onClick={() => setTileStyle("clean")}
                className={`rounded-md px-2 py-1 font-medium transition-colors ${
                  tileStyle === "clean"
                    ? "bg-white text-brand-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Clean
              </button>
              <button
                type="button"
                onClick={() => setTileStyle("osm")}
                className={`rounded-md px-2 py-1 font-medium transition-colors ${
                  tileStyle === "osm"
                    ? "bg-white text-brand-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                OSM
              </button>
            </div>
          </div>
        </div>

        {/* Leaflet Map Canvas */}
        <div className="h-[540px] w-full">
          <MapContainer
            center={CENTER}
            zoom={12}
            className="h-full w-full"
            scrollWheelZoom
          >
            <TileLayer attribution={tile.attribution} url={tile.url} />
            <CameraController focusTarget={focusTarget} />

            {/* Stations */}
            {stations.map((st) => (
              <Marker
                key={`st-${st.name}`}
                position={[st.lat, st.lon]}
                icon={getStationIcon(st.available, st.total)}
              >
                <Tooltip direction="top" offset={[0, -14]}>
                  <span className="text-xs font-medium">
                    Station {st.name} ({st.available}/{st.total})
                  </span>
                </Tooltip>
                <Popup>
                  <div className="space-y-0.5 text-xs">
                    <div className="font-semibold text-slate-900">
                      Station: {st.name}
                    </div>
                    <div className="text-slate-600">
                      {st.available} / {st.total} units available
                    </div>
                  </div>
                </Popup>
              </Marker>
            ))}

            {/* Hospitals */}
            {hospitals.map((h) => (
              <Marker
                key={h.id}
                position={[h.lat, h.lon]}
                icon={getHospitalIcon()}
              >
                <Tooltip direction="top" offset={[0, -12]}>
                  <span className="text-xs font-medium">
                    {h.name} · {h.beds_available} beds
                  </span>
                </Tooltip>
                <Popup>
                  <div className="space-y-0.5 text-xs">
                    <div className="font-semibold text-teal-900">{h.name}</div>
                    <div className="text-slate-700">
                      Free beds:{" "}
                      <span className="font-semibold">{h.beds_available}</span>
                    </div>
                    <div className="text-slate-500">
                      Units: {h.units.join(", ")}
                    </div>
                  </div>
                </Popup>
              </Marker>
            ))}

            {/* Animated Route Trails (traveled solid + remaining dashed) */}
            {activeMotions.map((au) => {
              const isReturning = au.phase === "returning";
              const solidColor = isReturning ? "#0284c7" : "#dc2626";
              const dashColor = isReturning ? "#38bdf8" : "#ef4444";
              return (
                <div key={`route-${au.unit.id}`}>
                  {au.traveledPath.length >= 2 ? (
                    <Polyline
                      positions={au.traveledPath}
                      pathOptions={{
                        color: solidColor,
                        weight: 3.5,
                        opacity: 0.85,
                      }}
                    />
                  ) : null}
                  {au.remainingPath.length >= 2 && au.phase !== "on_scene" ? (
                    <Polyline
                      positions={au.remainingPath}
                      pathOptions={{
                        color: dashColor,
                        weight: 2.5,
                        dashArray: "7 7",
                        opacity: 0.75,
                        className: "edl-route-dash",
                      }}
                    />
                  ) : null}
                </div>
              );
            })}

            {/* Active Incident Beacons */}
            {activeIncidents.map((inc) => {
              const pos = incidentCoords(inc);
              if (!pos) {
                return null;
              }
              return (
                <Marker
                  key={inc.id}
                  position={pos}
                  icon={getIncidentIcon()}
                  zIndexOffset={400}
                >
                  <Tooltip direction="top" offset={[0, -14]}>
                    <span className="font-mono text-xs font-semibold text-red-700">
                      {inc.id} · {String(inc.payload.type ?? "emergency")}
                    </span>
                  </Tooltip>
                  <Popup>
                    <div className="space-y-1 text-xs">
                      <div className="font-mono font-semibold text-red-700">
                        {inc.id}
                      </div>
                      <div>
                        Type:{" "}
                        <span className="font-medium capitalize">
                          {String(inc.payload.type ?? "unknown")}
                        </span>
                      </div>
                      {inc.payload.location_name ? (
                        <div>
                          Location: {String(inc.payload.location_name)}
                        </div>
                      ) : null}
                      <div>
                        Assigned:{" "}
                        <span className="font-mono">
                          {inc.assigned_units.join(", ")}
                        </span>
                      </div>
                    </div>
                  </Popup>
                </Marker>
              );
            })}

            {/* Animated Fleet Units */}
            {animatedUnits.map((au) => {
              const badge = phaseBadge(au.phase);
              const isMoving =
                au.phase === "en_route" || au.phase === "returning";
              return (
                <Marker
                  key={au.unit.id}
                  position={au.position}
                  icon={getUnitIcon(au.unit.kind, au.unit.status, au.phase)}
                  zIndexOffset={isMoving ? 600 : au.phase === "on_scene" ? 500 : 200}
                >
                  <Tooltip direction="top" offset={[0, -14]}>
                    <span className="font-mono text-xs font-semibold">
                      {au.unit.id}
                    </span>{" "}
                    <span className="text-[11px] text-slate-600">
                      ({badge.label}
                      {isMoving
                        ? ` · ${Math.round(au.progress * 100)}%`
                        : ""}
                      )
                    </span>
                  </Tooltip>
                  <Popup>
                    <div className="space-y-1 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-900">
                          {au.unit.id}
                        </span>
                        <span
                          className={`rounded-full border px-1.5 py-0.5 text-[10px] font-medium ${badge.cls}`}
                        >
                          {badge.label}
                        </span>
                      </div>
                      <div className="text-slate-700">
                        {au.unit.kind} ({au.unit.capabilities.join(", ")})
                      </div>
                      <div className="text-slate-500">
                        Station: {au.unit.station}
                      </div>
                      {au.incidentId ? (
                        <div className="font-mono text-slate-700">
                          Target: {au.incidentId}
                        </div>
                      ) : null}
                      {au.phase !== "at_station" ? (
                        <div className="text-slate-500">
                          Distance: {au.distanceKm.toFixed(1)} km (
                          {au.routeSource === "osrm" ? "road" : "direct"})
                          {isMoving
                            ? ` · ETA ${Math.ceil(au.etaSeconds)}s`
                            : ""}
                        </div>
                      ) : null}
                    </div>
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>
        </div>

        {/* Legend Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50/90 px-4 py-2.5 text-xs text-slate-600">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" />
              Available
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-red-600" />
              En route / On scene
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-sky-600" />
              Returning to station
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-slate-500" />
              Out of service
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-teal-700 text-[9px] font-bold text-white">
                H
              </span>
              Hospital
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-flex h-4 w-4 items-center justify-center rounded bg-slate-900 text-[8px] font-bold text-white">
                S
              </span>
              Station
            </span>
          </div>

          <div className="text-[11px] text-slate-500">
            {enRouteCount > 0 || returningCount > 0 ? (
              <span>
                {enRouteCount} en route · {returningCount} returning
                {roadCount > 0 ? " · road routing active" : ""}
              </span>
            ) : (
              <span>All units stationed or on scene</span>
            )}
          </div>
        </div>
      </div>

      {/* Live Movement Telemetry Strip */}
      <ActiveMovementsPanel
        motions={activeMotions}
        onFocus={(pos) => setFocusTarget(pos)}
      />
    </div>
  );
}

function ActiveMovementsPanel({
  motions,
  onFocus,
}: {
  motions: AnimatedUnit[];
  onFocus: (pos: LatLng) => void;
}) {
  return (
    <section
      className="rounded-xl border border-slate-200/90 bg-white shadow-sm"
      aria-label="Live unit movements"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Active unit movements ({motions.length})
          </h2>
          <p className="text-xs text-slate-500">
            Click a unit to center the map on its live position.
          </p>
        </div>
      </div>

      {motions.length === 0 ? (
        <div className="px-5 py-6 text-center text-xs text-slate-500">
          No units currently in transit. Dispatch an incident from the Dispatch
          console to watch units travel from their station to the scene.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-2 lg:grid-cols-3">
          {motions.map((au) => {
            const badge = phaseBadge(au.phase);
            const pct = Math.round(au.progress * 100);
            const isReturning = au.phase === "returning";
            return (
              <button
                key={au.unit.id}
                type="button"
                onClick={() => onFocus(au.position)}
                className="group rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-left transition-all hover:border-brand-500/50 hover:bg-white hover:shadow-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-slate-900 group-hover:text-brand-700">
                    {au.unit.id}
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${badge.cls}`}
                  >
                    {badge.label}
                  </span>
                </div>

                <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    {au.unit.station} →{" "}
                    <span className="font-mono font-medium text-slate-700">
                      {isReturning ? au.unit.station : (au.incidentId ?? "—")}
                    </span>
                  </span>
                  <span className="tabular-nums">
                    {au.distanceKm.toFixed(1)} km
                  </span>
                </div>

                <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full rounded-full transition-all duration-150 ${
                      isReturning ? "bg-sky-500" : "bg-red-600"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>

                <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-500">
                  <span className="tabular-nums font-medium">
                    {au.phase === "on_scene"
                      ? "Arrived on scene"
                      : `${pct}% · ETA ${Math.ceil(au.etaSeconds)}s`}
                  </span>
                  <span className="uppercase tracking-wide">
                    {au.routeSource === "osrm" ? "Road" : "Direct"}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
