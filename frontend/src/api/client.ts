import type { components } from "./schema";

export type Evidence = components["schemas"]["EvidenceOut"];
export type IncidentIn = components["schemas"]["IncidentIn"];
export type Incident = components["schemas"]["IncidentOut"];
export type ExtractRequest = components["schemas"]["ExtractRequest"];
export type ExtractResponse = components["schemas"]["ExtractResponse"];
export type DispatchResult = components["schemas"]["DispatchResultOut"];
export type ReleaseResult = components["schemas"]["ReleaseResultOut"];
export type DischargeResult = components["schemas"]["DischargeResultOut"];
export type Unit = components["schemas"]["UnitOut"];
export type Hospital = components["schemas"]["HospitalOut"];
export type Place = components["schemas"]["PlaceOut"];
export type IncidentRecord = components["schemas"]["IncidentRecordOut"];
export type PendingRequest = components["schemas"]["PendingRequestOut"];
export type RuleSummary = components["schemas"]["RuleSummaryOut"];
export type RulesListResponse = components["schemas"]["RulesListResponse"];
export type RuleValidateRequest = components["schemas"]["RuleValidateRequest"];
export type RuleError = components["schemas"]["RuleErrorOut"];
export type RuleValidateResponse = components["schemas"]["RuleValidateResponse"];
export type RuleGenerateRequest = components["schemas"]["RuleGenerateRequest"];
export type GateResult = components["schemas"]["GateResultOut"];
export type GenerationReport = components["schemas"]["GenerationReportOut"];
export type ApproveRuleResponse = components["schemas"]["ApproveRuleResponse"];
export type RaceRunRequest = components["schemas"]["RaceRunRequest"];
export type RaceConflict = components["schemas"]["RaceConflictOut"];
export type RaceReport = components["schemas"]["RaceReportOut"];
export type HealthResponse = components["schemas"]["HealthResponse"];

export interface ApiEventMessage {
  kind:
    | "unit_assigned"
    | "unit_released"
    | "pending_enqueued"
    | "pending_served"
    | "pending_cancelled"
    | "bed_reserved"
    | "bed_released"
    | "rule_approved";
  seq: number;
  data: Record<string, unknown>;
}

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload.detail)) {
        detail = payload.detail
          .map((item: { msg?: string }) => item.msg ?? JSON.stringify(item))
          .join("; ");
      }
    } catch {
      // Keep status fallback when response is not JSON.
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export const api = {
  getHealth: () => request<HealthResponse>("/api/health"),
  getFleet: () => request<Unit[]>("/api/fleet"),
  getHospitals: () => request<Hospital[]>("/api/hospitals"),
  getIncidents: () => request<IncidentRecord[]>("/api/incidents"),
  getPending: () => request<PendingRequest[]>("/api/pending"),
  getPlaces: () => request<Place[]>("/api/places"),
  getRules: () => request<RulesListResponse>("/api/rules"),
  extract: (body: ExtractRequest) =>
    request<ExtractResponse>("/api/extract", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  dispatch: (incident: IncidentIn) =>
    request<DispatchResult>("/api/dispatch", {
      method: "POST",
      body: JSON.stringify({ incident }),
    }),
  releaseIncident: (incidentId: string) =>
    request<ReleaseResult>(
      `/api/incidents/${encodeURIComponent(incidentId)}/release`,
      { method: "POST" },
    ),
  dischargeIncident: (incidentId: string) =>
    request<DischargeResult>(
      `/api/incidents/${encodeURIComponent(incidentId)}/discharge`,
      { method: "POST" },
    ),
  validateRules: (body: RuleValidateRequest) =>
    request<RuleValidateResponse>("/api/rules/validate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  generateRule: (body: RuleGenerateRequest) =>
    request<GenerationReport>("/api/rules/generate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  approveRuleGeneration: (generationId: number) =>
    request<ApproveRuleResponse>(
      `/api/rules/generations/${encodeURIComponent(String(generationId))}/approve`,
      { method: "POST" },
    ),
  runRace: (body: RaceRunRequest) =>
    request<RaceReport>("/api/race/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export function eventsWebSocketUrl(): string {
  const custom = import.meta.env.VITE_WS_URL as string | undefined;
  if (custom) {
    return custom;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/events`;
}
