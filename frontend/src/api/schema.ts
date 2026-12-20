/**
 * API schema types matching FastAPI's OpenAPI specification (api/schemas.py).
 * Regenerate from a running backend with:
 *   npm run gen:api
 */

export interface components {
  schemas: {
    EvidenceOut: {
      field: string;
      value: unknown;
      start: number;
      end: number;
      text: string;
    };
    IncidentIn: {
      type: string;
      description: string;
      lat: number;
      lon: number;
      location_name: string;
      injured?: number;
      floors?: number | null;
      building?: string | null;
      condition?: string | null;
      severity?: string | null;
      armed?: boolean;
      hazmat?: boolean;
      trapped?: boolean;
    };
    IncidentOut: {
      type: string;
      description: string;
      lat: number;
      lon: number;
      location_name: string;
      injured: number;
      floors: number | null;
      building: string | null;
      condition: string | null;
      severity: string | null;
      armed: boolean;
      hazmat: boolean;
      trapped: boolean;
    };
    ExtractRequest: {
      text: string;
      extractor?: "rules" | "llm";
    };
    ExtractResponse: {
      fields: Record<string, unknown>;
      missing: string[];
      evidence: components["schemas"]["EvidenceOut"][];
      source: string;
      incident: components["schemas"]["IncidentOut"] | null;
    };
    DispatchRequest: {
      incident: components["schemas"]["IncidentIn"];
    };
    PlanRequestOut: {
      kind: string;
      capability: string | null;
      count: number;
    };
    DispatchPlanOut: {
      fired_rules: string[];
      requests: components["schemas"]["PlanRequestOut"][];
      radius_km: number;
      fallback_km: number | null;
      route_needed: boolean;
      hospital_unit: string | null;
      notify: string[];
    };
    AssignmentOut: {
      resource_id: string;
      kind: string;
      capability: string | null;
      station: string;
      distance_km: number;
    };
    HospitalReservationOut: {
      id: string;
      name: string;
      distance_km: number;
      unit: string;
    };
    ShortfallOut: {
      kind: string;
      capability: string | null;
      requested: number;
      assigned: number;
      missing: number;
      text: string;
    };
    PendingRequestOut: {
      id: number;
      incident_id: string;
      kind: string;
      capability: string | null;
      count_remaining: number;
      lat: number;
      lon: number;
      max_radius_km: number;
      created_at: string;
    };
    ServedRequestOut: {
      request_id: number;
      incident_id: string;
      resource_id: string;
      kind: string;
      capability: string | null;
      distance_km: number;
      remaining: number;
    };
    DispatchResultOut: {
      incident_id: string;
      plan: components["schemas"]["DispatchPlanOut"];
      assignments: components["schemas"]["AssignmentOut"][];
      hospital: components["schemas"]["HospitalReservationOut"] | null;
      shortfalls: components["schemas"]["ShortfallOut"][];
      hospital_shortfall: string | null;
      queued: components["schemas"]["PendingRequestOut"][];
      escalated: boolean;
      notifications: string[];
    };
    ReleaseResultOut: {
      incident_id: string;
      released: string[];
      served: components["schemas"]["ServedRequestOut"][];
      cancelled: components["schemas"]["PendingRequestOut"][];
    };
    BedReleaseOut: {
      incident_id: string;
      hospital_id: string;
      unit: string;
    };
    DischargeResultOut: {
      incident_id: string;
      discharged: boolean;
      bed: components["schemas"]["BedReleaseOut"] | null;
    };
    UnitOut: {
      id: string;
      kind: string;
      capabilities: string[];
      station: string;
      lat: number;
      lon: number;
      status: string;
      incident_id: string | null;
    };
    HospitalOut: {
      id: string;
      name: string;
      units: string[];
      lat: number;
      lon: number;
      beds_available: number;
    };
    PlaceOut: {
      name: string;
      lat: number;
      lon: number;
    };
    IncidentHospitalOut: {
      hospital_id: string;
      unit: string;
      discharged: boolean;
    };
    IncidentRecordOut: {
      id: string;
      payload: Record<string, unknown>;
      created_at: string;
      assigned_units: string[];
      hospital: components["schemas"]["IncidentHospitalOut"] | null;
    };
    RuleSummaryOut: {
      name: string;
      priority: number;
      line: number;
      has_dispatch: boolean;
      within_km: number | null;
      fallback_km: number | null;
      route_unit: string | null;
      has_route: boolean;
      notify: string[];
    };
    RuleFileOut: {
      name: string;
      path: string;
      readonly: boolean;
      source: string;
      rules: components["schemas"]["RuleSummaryOut"][];
    };
    RulesListResponse: {
      files: components["schemas"]["RuleFileOut"][];
    };
    HealthResponse: {
      status: "ok";
      llm_enabled: boolean;
      parser_default: string;
      rules_loaded: number;
    };
  };
}
