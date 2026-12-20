/**
 * Tests for DispatchConsolePage.
 *
 * Partitions
 * ----------
 * extractor toggle : LLM disabled when llm_enabled=false
 * extract flow     : complete §1.1 sentence (evidence + dispatch + result with
 *                    rule priorities) · missing location (field highlighted,
 *                    dispatch disabled until filled via places dropdown)
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DispatchConsolePage } from "../pages/DispatchConsolePage";

const SPEC_SENTENCE =
  "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped";

function jsonResp(data: unknown) {
  return Promise.resolve({
    ok: true,
    json: () => Promise.resolve(data),
  });
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <DispatchConsolePage />
    </QueryClientProvider>,
  );
}

describe("DispatchConsolePage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith("/api/health")) {
          return jsonResp({
            status: "ok",
            llm_enabled: false,
            parser_default: "handwritten",
            rules_loaded: 12,
          });
        }
        if (url.endsWith("/api/places")) {
          return jsonResp([
            { name: "Blue Area", lat: 33.71, lon: 73.055 },
            { name: "G-9", lat: 33.693, lon: 73.031 },
          ]);
        }
        if (url.endsWith("/api/rules")) {
          return jsonResp({
            files: [
              {
                name: "dispatch_rules.edl",
                path: "rules/dispatch_rules.edl",
                readonly: true,
                source: "",
                rules: [
                  {
                    name: "burn_victims",
                    priority: 80,
                    line: 1,
                    has_dispatch: true,
                    within_km: 10,
                    fallback_km: 20,
                    route_unit: "burns",
                    has_route: true,
                    notify: [],
                  },
                ],
              },
            ],
          });
        }
        if (url.endsWith("/api/extract") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as { text: string };
          if (body.text.includes("Blue Area")) {
            return jsonResp({
              fields: {
                type: "fire",
                floors: 14,
                injured: 2,
                trapped: true,
                location_name: "Blue Area",
                lat: 33.71,
                lon: 73.055,
              },
              missing: [],
              evidence: [
                {
                  field: "type",
                  value: "fire",
                  start: 0,
                  end: 4,
                  text: "Fire",
                },
              ],
              source: "rules",
              incident: null,
            });
          }
          return jsonResp({
            fields: { type: "accident", injured: 3 },
            missing: ["location"],
            evidence: [
              {
                field: "type",
                value: "accident",
                start: 4,
                end: 9,
                text: "crash",
              },
            ],
            source: "rules",
            incident: null,
          });
        }
        if (url.endsWith("/api/dispatch") && init?.method === "POST") {
          return jsonResp({
            incident_id: "INC-0001",
            plan: {
              fired_rules: ["burn_victims"],
              requests: [{ kind: "ambulance", capability: "ALS", count: 1 }],
              radius_km: 10,
              fallback_km: 20,
              route_needed: true,
              hospital_unit: "burns",
              notify: ["fire_chief"],
            },
            assignments: [
              {
                resource_id: "AMB-03",
                kind: "ambulance",
                capability: "ALS",
                station: "Blue Area",
                distance_km: 0,
              },
            ],
            hospital: {
              id: "H-PIMS",
              name: "PIMS Islamabad",
              distance_km: 1.0,
              unit: "burns",
            },
            shortfalls: [],
            hospital_shortfall: null,
            queued: [],
            escalated: false,
            notifications: ["fire_chief: fire INC-0001"],
          });
        }
        return jsonResp([]);
      }),
    );
  });

  it("disables LLM toggle when llm_enabled is false", async () => {
    renderPage();
    const llmButton = await screen.findByRole("button", { name: "LLM" });
    expect(llmButton).toBeDisabled();
  });

  it("extracts, highlights evidence, dispatches, and renders priorities", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByText("Use §1.1 example sentence"));
    expect(screen.getByLabelText("Operator report")).toHaveValue(SPEC_SENTENCE);

    await user.click(screen.getByRole("button", { name: "Extract" }));
    expect(await screen.findByTitle("type = fire")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Dispatch units" }));
    const result = await screen.findByTestId("dispatch-result");
    expect(result).toHaveTextContent("INC-0001");
    expect(result).toHaveTextContent("AMB-03");
    expect(result).toHaveTextContent("burn_victims");
    expect(result).toHaveTextContent("p=80");
    expect(result).toHaveTextContent("PIMS Islamabad");
  });

  it("keeps Dispatch disabled on missing location until operator picks a place", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.type(
      screen.getByLabelText("Operator report"),
      "Car crash, 3 people injured",
    );
    await user.click(screen.getByRole("button", { name: "Extract" }));

    expect(await screen.findByText("Missing: location")).toBeInTheDocument();
    const dispatchBtn = screen.getByRole("button", { name: "Dispatch units" });
    expect(dispatchBtn).toBeDisabled();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: "G-9" })).toBeInTheDocument();
    });
    await user.selectOptions(screen.getByLabelText("Known location"), "G-9");
    expect(dispatchBtn).toBeEnabled();
  });
});
