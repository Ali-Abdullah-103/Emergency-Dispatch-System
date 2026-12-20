import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ExtractRequest,
  type IncidentIn,
  type RaceRunRequest,
  type RuleGenerateRequest,
  type RuleValidateRequest,
} from "./client";

export const queryKeys = {
  health: ["health"] as const,
  fleet: ["fleet"] as const,
  hospitals: ["hospitals"] as const,
  incidents: ["incidents"] as const,
  pending: ["pending"] as const,
  places: ["places"] as const,
  rules: ["rules"] as const,
};

export function useHealth() {
  return useQuery({ queryKey: queryKeys.health, queryFn: api.getHealth });
}

export function useFleet() {
  return useQuery({ queryKey: queryKeys.fleet, queryFn: api.getFleet });
}

export function useHospitals() {
  return useQuery({ queryKey: queryKeys.hospitals, queryFn: api.getHospitals });
}

export function useIncidents() {
  return useQuery({ queryKey: queryKeys.incidents, queryFn: api.getIncidents });
}

export function usePending() {
  return useQuery({ queryKey: queryKeys.pending, queryFn: api.getPending });
}

export function usePlaces() {
  return useQuery({
    queryKey: queryKeys.places,
    queryFn: api.getPlaces,
    staleTime: 5 * 60_000,
  });
}

export function useRules() {
  return useQuery({
    queryKey: queryKeys.rules,
    queryFn: api.getRules,
    staleTime: 60_000,
  });
}

export function useExtractMutation() {
  return useMutation({
    mutationFn: (body: ExtractRequest) => api.extract(body),
  });
}

export function useDispatchMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (incident: IncidentIn) => api.dispatch(incident),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.fleet });
      void qc.invalidateQueries({ queryKey: queryKeys.hospitals });
      void qc.invalidateQueries({ queryKey: queryKeys.incidents });
      void qc.invalidateQueries({ queryKey: queryKeys.pending });
    },
  });
}

export function useReleaseMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (incidentId: string) => api.releaseIncident(incidentId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.fleet });
      void qc.invalidateQueries({ queryKey: queryKeys.incidents });
      void qc.invalidateQueries({ queryKey: queryKeys.pending });
    },
  });
}

export function useDischargeMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (incidentId: string) => api.dischargeIncident(incidentId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.hospitals });
      void qc.invalidateQueries({ queryKey: queryKeys.incidents });
    },
  });
}

export function useValidateRulesMutation() {
  return useMutation({
    mutationFn: (body: RuleValidateRequest) => api.validateRules(body),
  });
}

export function useGenerateRuleMutation() {
  return useMutation({
    mutationFn: (body: RuleGenerateRequest) => api.generateRule(body),
  });
}

export function useApproveRuleMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (generationId: number) =>
      api.approveRuleGeneration(generationId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.rules });
      void qc.invalidateQueries({ queryKey: queryKeys.health });
    },
  });
}

export function useRunRaceMutation() {
  return useMutation({
    mutationFn: (body: RaceRunRequest) => api.runRace(body),
  });
}
