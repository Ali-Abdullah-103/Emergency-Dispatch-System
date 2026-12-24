export type LatLng = [number, number];

export type RouteSource = "osrm" | "straight";

export interface RoutePath {
  points: LatLng[];
  totalKm: number;
  source: RouteSource;
}

export interface InterpolatedPosition {
  pos: LatLng;
  bearingDeg: number;
}

const EARTH_RADIUS_KM = 6371;
const OSRM_BASE = "https://router.project-osrm.org/route/v1/driving";
const OSRM_TIMEOUT_MS = 3500;

const routeCache = new Map<string, RoutePath>();

function toRad(deg: number): number {
  return (deg * Math.PI) / 180;
}

export function haversineKm(a: LatLng, b: LatLng): number {
  const dLat = toRad(b[0] - a[0]);
  const dLon = toRad(b[1] - a[1]);
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function pathLengthKm(points: LatLng[]): number {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const prev = points[i - 1];
    const curr = points[i];
    if (prev && curr) {
      total += haversineKm(prev, curr);
    }
  }
  return total;
}

export function bearingDegrees(a: LatLng, b: LatLng): number {
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const dLon = toRad(b[1] - a[1]);
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x =
    Math.cos(lat1) * Math.sin(lat2) -
    Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

export function interpolateAlongPath(
  points: LatLng[],
  rawProgress: number,
): InterpolatedPosition {
  const first = points[0];
  if (!first) {
    return { pos: [0, 0], bearingDeg: 0 };
  }
  const last = points[points.length - 1] ?? first;
  if (points.length === 1) {
    return { pos: first, bearingDeg: 0 };
  }

  const progress = Math.max(0, Math.min(1, rawProgress));
  if (progress <= 0) {
    const second = points[1] ?? last;
    return { pos: first, bearingDeg: bearingDegrees(first, second) };
  }
  if (progress >= 1) {
    const prev = points[points.length - 2] ?? first;
    return { pos: last, bearingDeg: bearingDegrees(prev, last) };
  }

  const segLengths: number[] = [];
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const p0 = points[i - 1];
    const p1 = points[i];
    const len = p0 && p1 ? haversineKm(p0, p1) : 0;
    segLengths.push(len);
    total += len;
  }

  if (total <= 1e-9) {
    return { pos: last, bearingDeg: 0 };
  }

  const targetDist = total * progress;
  let acc = 0;
  for (let i = 0; i < segLengths.length; i++) {
    const segLen = segLengths[i] ?? 0;
    const p0 = points[i];
    const p1 = points[i + 1];
    if (!p0 || !p1) {
      continue;
    }
    if (acc + segLen >= targetDist && segLen > 1e-9) {
      const localT = (targetDist - acc) / segLen;
      return {
        pos: [
          p0[0] + (p1[0] - p0[0]) * localT,
          p0[1] + (p1[1] - p0[1]) * localT,
        ],
        bearingDeg: bearingDegrees(p0, p1),
      };
    }
    acc += segLen;
  }

  const prev = points[points.length - 2] ?? first;
  return { pos: last, bearingDeg: bearingDegrees(prev, last) };
}

export function splitPathAtProgress(
  points: LatLng[],
  rawProgress: number,
): { traveled: LatLng[]; remaining: LatLng[] } {
  const first = points[0];
  if (!first || points.length < 2) {
    return { traveled: [...points], remaining: [...points] };
  }

  const progress = Math.max(0, Math.min(1, rawProgress));
  if (progress <= 0) {
    return { traveled: [first], remaining: [...points] };
  }
  if (progress >= 1) {
    const last = points[points.length - 1] ?? first;
    return { traveled: [...points], remaining: [last] };
  }

  const segLengths: number[] = [];
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const p0 = points[i - 1];
    const p1 = points[i];
    const len = p0 && p1 ? haversineKm(p0, p1) : 0;
    segLengths.push(len);
    total += len;
  }

  if (total <= 1e-9) {
    return { traveled: [...points], remaining: [...points] };
  }

  const targetDist = total * progress;
  let acc = 0;
  for (let i = 0; i < segLengths.length; i++) {
    const segLen = segLengths[i] ?? 0;
    const p0 = points[i];
    const p1 = points[i + 1];
    if (!p0 || !p1) {
      continue;
    }
    if (acc + segLen >= targetDist && segLen > 1e-9) {
      const localT = (targetDist - acc) / segLen;
      const mid: LatLng = [
        p0[0] + (p1[0] - p0[0]) * localT,
        p0[1] + (p1[1] - p0[1]) * localT,
      ];
      return {
        traveled: [...points.slice(0, i + 1), mid],
        remaining: [mid, ...points.slice(i + 1)],
      };
    }
    acc += segLen;
  }

  const last = points[points.length - 1] ?? first;
  return { traveled: [...points], remaining: [last] };
}

export function buildStraightRoute(from: LatLng, to: LatLng): RoutePath {
  return {
    points: [from, to],
    totalKm: haversineKm(from, to),
    source: "straight",
  };
}

function cacheKey(from: LatLng, to: LatLng): string {
  return `${from[0].toFixed(4)},${from[1].toFixed(4)}->${to[0].toFixed(4)},${to[1].toFixed(4)}`;
}

export function clearRouteCache(): void {
  routeCache.clear();
}

interface OsrmResponse {
  code?: string;
  routes?: Array<{
    distance?: number;
    geometry?: {
      coordinates?: Array<[number, number]>;
    };
  }>;
}

export async function fetchRoadRoute(
  from: LatLng,
  to: LatLng,
  signal?: AbortSignal,
): Promise<RoutePath> {
  const direct = buildStraightRoute(from, to);
  if (direct.totalKm < 0.05) {
    return direct;
  }

  const key = cacheKey(from, to);
  const cached = routeCache.get(key);
  if (cached) {
    return cached;
  }

  const controller = new AbortController();
  const timeout = globalThis.setTimeout(
    () => controller.abort(),
    OSRM_TIMEOUT_MS,
  );
  const onExternalAbort = () => controller.abort();
  signal?.addEventListener("abort", onExternalAbort, { once: true });

  try {
    const url = `${OSRM_BASE}/${from[1]},${from[0]};${to[1]},${to[0]}?overview=full&geometries=geojson`;
    const res = await fetch(url, { signal: controller.signal });
    if (!res.ok) {
      return direct;
    }
    const payload = (await res.json()) as OsrmResponse;
    const coords = payload.routes?.[0]?.geometry?.coordinates;
    if (payload.code !== "Ok" || !coords || coords.length < 2) {
      return direct;
    }
    const roadPoints: LatLng[] = [
      from,
      ...coords.map(([lon, lat]): LatLng => [lat, lon]),
      to,
    ];
    const totalKm =
      typeof payload.routes?.[0]?.distance === "number" &&
      payload.routes[0].distance > 0
        ? payload.routes[0].distance / 1000
        : pathLengthKm(roadPoints);

    const result: RoutePath = {
      points: roadPoints,
      totalKm,
      source: "osrm",
    };
    routeCache.set(key, result);
    return result;
  } catch {
    return direct;
  } finally {
    globalThis.clearTimeout(timeout);
    signal?.removeEventListener("abort", onExternalAbort);
  }
}
