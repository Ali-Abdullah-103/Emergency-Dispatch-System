import { useEffect, useMemo, useRef, useState } from "react";
import type { IncidentRecord, Unit } from "../api/client";
import {
  buildStraightRoute,
  fetchRoadRoute,
  interpolateAlongPath,
  splitPathAtProgress,
  type LatLng,
  type RoutePath,
  type RouteSource,
} from "./routing";

export type UnitPhase = "at_station" | "en_route" | "on_scene" | "returning";

export interface AnimatedUnit {
  unit: Unit;
  stationPos: LatLng;
  position: LatLng;
  bearingDeg: number;
  phase: UnitPhase;
  progress: number;
  incidentId: string | null;
  routeSource: RouteSource;
  traveledPath: LatLng[];
  remainingPath: LatLng[];
  distanceKm: number;
  etaSeconds: number;
}

interface MotionRecord {
  phase: UnitPhase;
  incidentId: string | null;
  from: LatLng;
  to: LatLng;
  route: RoutePath;
  progress: number;
  durationSec: number;
  routeRequestedKey: string | null;
}

export interface SimulationOptions {
  speed: number;
  paused: boolean;
  useRoadRouting: boolean;
  replayToken: number;
}

function incidentCoords(inc: IncidentRecord): LatLng | null {
  const lat = Number(inc.payload.lat);
  const lon = Number(inc.payload.lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
    return null;
  }
  return [lat, lon];
}

// Offset units clustered at the same station slightly so each badge is distinct.
export function stationOffsetPosition(
  unit: Unit,
  indexAtStation: number,
): LatLng {
  const angle = indexAtStation * 1.15;
  const radius = 0.0018;
  return [
    unit.lat + Math.sin(angle) * radius,
    unit.lon + Math.cos(angle) * radius,
  ];
}

function tripDurationSeconds(distanceKm: number): number {
  // Smooth demo cadence: ~4.5s for short hops up to ~15s for cross-city runs at 1x.
  return Math.max(4.5, Math.min(15, distanceKm / 0.35 + 2.5));
}

function buildRouteKey(
  from: LatLng,
  to: LatLng,
  useRoadRouting: boolean,
): string {
  return `${useRoadRouting ? "road" : "direct"}:${from[0].toFixed(4)},${from[1].toFixed(4)}->${to[0].toFixed(4)},${to[1].toFixed(4)}`;
}

export function useUnitSimulation(
  units: Unit[],
  incidents: IncidentRecord[],
  options: SimulationOptions,
): AnimatedUnit[] {
  const { speed, paused, useRoadRouting, replayToken } = options;
  const motionsRef = useRef<Map<string, MotionRecord>>(new Map());
  const lastReplayRef = useRef<number>(replayToken);
  const [, setTick] = useState(0);

  const stationPositions = useMemo(() => {
    const counters = new Map<string, number>();
    const map = new Map<string, LatLng>();
    for (const unit of units) {
      const idx = counters.get(unit.station) ?? 0;
      counters.set(unit.station, idx + 1);
      map.set(unit.id, stationOffsetPosition(unit, idx));
    }
    return map;
  }, [units]);

  const incidentById = useMemo(() => {
    const map = new Map<string, IncidentRecord>();
    for (const inc of incidents) {
      map.set(inc.id, inc);
    }
    return map;
  }, [incidents]);

  // Reconcile unit assignments/releases/replays into motion records and fetch road routes.
  useEffect(() => {
    const motions = motionsRef.current;
    const isReplay = replayToken !== lastReplayRef.current;
    lastReplayRef.current = replayToken;

    const abortController = new AbortController();
    const activeIds = new Set(units.map((u) => u.id));
    for (const existingId of motions.keys()) {
      if (!activeIds.has(existingId)) {
        motions.delete(existingId);
      }
    }

    const routeRequests: Array<{
      unitId: string;
      from: LatLng;
      to: LatLng;
      key: string;
    }> = [];

    for (const unit of units) {
      const home = stationPositions.get(unit.id) ?? [unit.lat, unit.lon];
      const existing = motions.get(unit.id);
      const assignedIncident =
        unit.status === "assigned" && unit.incident_id
          ? incidentById.get(unit.incident_id)
          : undefined;
      const targetCoords = assignedIncident
        ? incidentCoords(assignedIncident)
        : null;

      if (assignedIncident && targetCoords) {
        const needsNewTrip =
          !existing ||
          isReplay ||
          existing.incidentId !== assignedIncident.id ||
          (existing.phase !== "en_route" && existing.phase !== "on_scene");

        if (needsNewTrip) {
          const startPos =
            !existing || isReplay
              ? home
              : interpolateAlongPath(existing.route.points, existing.progress)
                  .pos;
          const straight = buildStraightRoute(startPos, targetCoords);
          const key = buildRouteKey(startPos, targetCoords, useRoadRouting);
          motions.set(unit.id, {
            phase: "en_route",
            incidentId: assignedIncident.id,
            from: startPos,
            to: targetCoords,
            route: straight,
            progress: 0,
            durationSec: tripDurationSeconds(straight.totalKm),
            routeRequestedKey: key,
          });
          if (useRoadRouting) {
            routeRequests.push({
              unitId: unit.id,
              from: startPos,
              to: targetCoords,
              key,
            });
          }
        } else if (existing) {
          const desiredKey = buildRouteKey(
            existing.from,
            existing.to,
            useRoadRouting,
          );
          if (existing.routeRequestedKey !== desiredKey) {
            existing.routeRequestedKey = desiredKey;
            if (!useRoadRouting) {
              const straight = buildStraightRoute(existing.from, existing.to);
              existing.route = straight;
              existing.durationSec = tripDurationSeconds(straight.totalKm);
            } else {
              routeRequests.push({
                unitId: unit.id,
                from: existing.from,
                to: existing.to,
                key: desiredKey,
              });
            }
          }
        }
      } else {
        // Unit is available or out_of_service.
        const wasDeployed =
          existing &&
          (existing.phase === "en_route" || existing.phase === "on_scene");

        if (wasDeployed && existing) {
          const currentPos = interpolateAlongPath(
            existing.route.points,
            existing.progress,
          ).pos;
          const straight = buildStraightRoute(currentPos, home);
          const key = buildRouteKey(currentPos, home, useRoadRouting);
          motions.set(unit.id, {
            phase: "returning",
            incidentId: null,
            from: currentPos,
            to: home,
            route: straight,
            progress: 0,
            durationSec: tripDurationSeconds(straight.totalKm),
            routeRequestedKey: key,
          });
          if (useRoadRouting) {
            routeRequests.push({
              unitId: unit.id,
              from: currentPos,
              to: home,
              key,
            });
          }
        } else if (!existing || existing.phase === "at_station") {
          motions.set(unit.id, {
            phase: "at_station",
            incidentId: null,
            from: home,
            to: home,
            route: buildStraightRoute(home, home),
            progress: 1,
            durationSec: 1,
            routeRequestedKey: null,
          });
        } else if (existing.phase === "returning") {
          const desiredKey = buildRouteKey(
            existing.from,
            existing.to,
            useRoadRouting,
          );
          if (existing.routeRequestedKey !== desiredKey) {
            existing.routeRequestedKey = desiredKey;
            if (!useRoadRouting) {
              const straight = buildStraightRoute(existing.from, existing.to);
              existing.route = straight;
              existing.durationSec = tripDurationSeconds(straight.totalKm);
            } else {
              routeRequests.push({
                unitId: unit.id,
                from: existing.from,
                to: existing.to,
                key: desiredKey,
              });
            }
          }
        }
      }
    }

    setTick((n) => n + 1);

    for (const req of routeRequests) {
      void fetchRoadRoute(req.from, req.to, abortController.signal).then(
        (roadRoute) => {
          if (abortController.signal.aborted) {
            return;
          }
          const current = motionsRef.current.get(req.unitId);
          if (!current || current.routeRequestedKey !== req.key) {
            return;
          }
          current.route = roadRoute;
          current.durationSec = tripDurationSeconds(roadRoute.totalKm);
          setTick((n) => n + 1);
        },
      );
    }

    return () => {
      abortController.abort();
    };
  }, [units, incidentById, stationPositions, useRoadRouting, replayToken]);

  // Smooth animation loop (only runs while at least one unit is actively moving).
  useEffect(() => {
    if (paused) {
      return;
    }

    let rafId = 0;
    let lastTime = performance.now();

    const step = (now: number) => {
      const dtSec = Math.min(0.1, (now - lastTime) / 1000);
      lastTime = now;

      let anyMoving = false;
      let changed = false;

      for (const motion of motionsRef.current.values()) {
        if (motion.phase === "en_route" || motion.phase === "returning") {
          const delta = (dtSec * speed) / Math.max(0.5, motion.durationSec);
          motion.progress = Math.min(1, motion.progress + delta);
          changed = true;
          if (motion.progress >= 1) {
            motion.phase =
              motion.phase === "en_route" ? "on_scene" : "at_station";
          } else {
            anyMoving = true;
          }
        }
      }

      if (changed) {
        setTick((n) => n + 1);
      }
      if (anyMoving) {
        rafId = window.requestAnimationFrame(step);
      }
    };

    const hasMoving = [...motionsRef.current.values()].some(
      (m) => m.phase === "en_route" || m.phase === "returning",
    );
    if (hasMoving) {
      rafId = window.requestAnimationFrame(step);
    }

    return () => {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [paused, speed, units, incidents, replayToken]);

  return units.map((unit) => {
    const stationPos = stationPositions.get(unit.id) ?? [unit.lat, unit.lon];
    const motion = motionsRef.current.get(unit.id);
    if (!motion || motion.phase === "at_station") {
      return {
        unit,
        stationPos,
        position: stationPos,
        bearingDeg: 0,
        phase: "at_station",
        progress: 1,
        incidentId: null,
        routeSource: "straight",
        traveledPath: [],
        remainingPath: [],
        distanceKm: 0,
        etaSeconds: 0,
      };
    }

    const { pos, bearingDeg } = interpolateAlongPath(
      motion.route.points,
      motion.progress,
    );
    const { traveled, remaining } = splitPathAtProgress(
      motion.route.points,
      motion.progress,
    );
    const remainingSec =
      motion.phase === "en_route" || motion.phase === "returning"
        ? Math.max(0, ((1 - motion.progress) * motion.durationSec) / speed)
        : 0;

    return {
      unit,
      stationPos,
      position: pos,
      bearingDeg,
      phase: motion.phase,
      progress: motion.progress,
      incidentId: motion.incidentId,
      routeSource: motion.route.source,
      traveledPath: traveled,
      remainingPath: remaining,
      distanceKm: motion.route.totalKm,
      etaSeconds: remainingSec,
    };
  });
}
