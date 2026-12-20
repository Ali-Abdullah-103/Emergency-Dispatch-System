import type { IncidentIn } from "../api/client";

export interface IncidentDraft {
  type: string;
  description: string;
  location_name: string;
  lat: string;
  lon: string;
  injured: string;
  floors: string;
  building: string;
  condition: string;
  severity: string;
  armed: boolean;
  hazmat: boolean;
  trapped: boolean;
}

export function draftFromExtraction(
  text: string,
  fields: Record<string, unknown>,
): IncidentDraft {
  const str = (key: string) =>
    fields[key] === undefined || fields[key] === null
      ? ""
      : String(fields[key]);
  return {
    type: str("type"),
    description: text,
    location_name: str("location_name"),
    lat: str("lat"),
    lon: str("lon"),
    injured: fields.injured === undefined ? "0" : String(fields.injured),
    floors: str("floors"),
    building: str("building"),
    condition: str("condition"),
    severity: str("severity"),
    armed: Boolean(fields.armed),
    hazmat: Boolean(fields.hazmat),
    trapped: Boolean(fields.trapped),
  };
}

export function missingDraftFields(draft: IncidentDraft): string[] {
  const missing: string[] = [];
  if (!draft.type.trim()) {
    missing.push("type");
  }
  const latNum = Number(draft.lat);
  const lonNum = Number(draft.lon);
  if (
    !draft.location_name.trim() ||
    draft.lat.trim() === "" ||
    draft.lon.trim() === "" ||
    !Number.isFinite(latNum) ||
    !Number.isFinite(lonNum)
  ) {
    missing.push("location");
  }
  return missing;
}

export function draftToIncidentIn(draft: IncidentDraft): IncidentIn {
  const injuredNum = Number.parseInt(draft.injured, 10);
  const floorsTrim = draft.floors.trim();
  const floorsNum = floorsTrim ? Number.parseInt(floorsTrim, 10) : null;
  return {
    type: draft.type,
    description: draft.description,
    location_name: draft.location_name.trim(),
    lat: Number(draft.lat),
    lon: Number(draft.lon),
    injured: Number.isNaN(injuredNum) ? 0 : injuredNum,
    floors: floorsNum !== null && !Number.isNaN(floorsNum) ? floorsNum : null,
    building: draft.building || null,
    condition: draft.condition || null,
    severity: draft.severity || null,
    armed: draft.armed,
    hazmat: draft.hazmat,
    trapped: draft.trapped,
  };
}
