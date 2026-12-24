/**
 * Tests for map routing, interpolation, and OSRM road-route fallback.
 *
 * Partitions
 * ----------
 * interpolateAlongPath : empty · single point · progress <= 0 · midpoint ·
 *                        progress >= 1 · multi-segment polyline
 * splitPathAtProgress  : progress=0 · midpoint · progress=1
 * fetchRoadRoute       : short hop (< 50m) skips network · valid OSRM GeoJSON
 *                        response cached · network error falls back to direct
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearRouteCache,
  fetchRoadRoute,
  haversineKm,
  interpolateAlongPath,
  splitPathAtProgress,
  type LatLng,
} from "../map/routing";

const BLUE_AREA: LatLng = [33.71, 73.055];
const F6: LatLng = [33.7294, 73.075];
const G9: LatLng = [33.693, 73.031];

describe("map/routing", () => {
  beforeEach(() => {
    clearRouteCache();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("interpolates endpoints and midpoints accurately along a polyline", () => {
    const path: LatLng[] = [
      [33.7, 73.0],
      [33.7, 73.1],
      [33.8, 73.1],
    ];

    expect(interpolateAlongPath([], 0.5).pos).toEqual([0, 0]);
    expect(interpolateAlongPath([BLUE_AREA], 0.5).pos).toEqual(BLUE_AREA);
    expect(interpolateAlongPath(path, 0).pos).toEqual([33.7, 73.0]);
    expect(interpolateAlongPath(path, 1).pos).toEqual([33.8, 73.1]);

    const mid = interpolateAlongPath(path, 0.5);
    expect(mid.pos[0]).toBeGreaterThanOrEqual(33.7);
    expect(mid.pos[0]).toBeLessThanOrEqual(33.8);
    expect(mid.pos[1]).toBeGreaterThan(73.05);
  });

  it("splits a path into traveled and remaining segments at progress", () => {
    const path: LatLng[] = [BLUE_AREA, F6];
    const startSplit = splitPathAtProgress(path, 0);
    expect(startSplit.traveled).toEqual([BLUE_AREA]);
    expect(startSplit.remaining).toEqual(path);

    const midSplit = splitPathAtProgress(path, 0.5);
    expect(midSplit.traveled).toHaveLength(2);
    expect(midSplit.remaining).toHaveLength(2);
    expect(midSplit.traveled[1]).toEqual(midSplit.remaining[0]);

    const endSplit = splitPathAtProgress(path, 1);
    expect(endSplit.traveled).toEqual(path);
    expect(endSplit.remaining).toEqual([F6]);
  });

  it("skips network requests for zero/tiny distances", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    const route = await fetchRoadRoute(BLUE_AREA, BLUE_AREA);
    expect(route.source).toBe("straight");
    expect(route.totalKm).toBe(0);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("uses OSRM road coordinates when available and caches the route", async () => {
    const fetchSpy = vi.fn(() =>
      Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            code: "Ok",
            routes: [
              {
                distance: 3200,
                geometry: {
                  coordinates: [
                    [73.055, 33.71],
                    [73.065, 33.72],
                    [73.075, 33.7294],
                  ],
                },
              },
            ],
          }),
      }),
    );
    vi.stubGlobal("fetch", fetchSpy);

    const first = await fetchRoadRoute(BLUE_AREA, F6);
    expect(first.source).toBe("osrm");
    expect(first.totalKm).toBeCloseTo(3.2, 2);
    expect(first.points.length).toBe(5); // from + 3 OSRM vertices + to

    const second = await fetchRoadRoute(BLUE_AREA, F6);
    expect(second).toBe(first);
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("falls back smoothly to straight-line route when OSRM fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new Error("offline"))),
    );

    const route = await fetchRoadRoute(BLUE_AREA, G9);
    expect(route.source).toBe("straight");
    expect(route.points).toEqual([BLUE_AREA, G9]);
    expect(route.totalKm).toBeCloseTo(haversineKm(BLUE_AREA, G9), 5);
  });
});
