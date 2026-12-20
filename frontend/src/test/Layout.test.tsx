/**
 * Tests for Layout sidebar navigation and live counters.
 *
 * Partitions
 * ----------
 * counters  : counts available units (excluding assigned/out_of_service),
 *             active incidents (assigned_units > 0), and pending rows
 * ws status : open · closed
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Layout } from "../components/Layout";

function mockJson(data: unknown) {
  return Promise.resolve({
    ok: true,
    json: () => Promise.resolve(data),
  });
}

describe("Layout", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.endsWith("/api/fleet")) {
          return mockJson([
            {
              id: "AMB-01",
              kind: "ambulance",
              capabilities: ["ALS"],
              station: "F-6",
              lat: 33.7294,
              lon: 73.075,
              status: "available",
              incident_id: null,
            },
            {
              id: "AMB-03",
              kind: "ambulance",
              capabilities: ["ALS"],
              station: "Blue Area",
              lat: 33.71,
              lon: 73.055,
              status: "assigned",
              incident_id: "INC-0001",
            },
            {
              id: "FT-01",
              kind: "fire_truck",
              capabilities: ["ladder"],
              station: "F-6",
              lat: 33.7294,
              lon: 73.075,
              status: "out_of_service",
              incident_id: null,
            },
          ]);
        }
        if (url.endsWith("/api/incidents")) {
          return mockJson([
            {
              id: "INC-0001",
              payload: { type: "fire" },
              created_at: "2026-12-20 10:00:00",
              assigned_units: ["AMB-03"],
              hospital: null,
            },
            {
              id: "INC-0002",
              payload: { type: "crime" },
              created_at: "2026-12-20 10:01:00",
              assigned_units: [],
              hospital: null,
            },
          ]);
        }
        if (url.endsWith("/api/pending")) {
          return mockJson([
            {
              id: 1,
              incident_id: "INC-0001",
              kind: "ambulance",
              capability: "ALS",
              count_remaining: 1,
              lat: 33.71,
              lon: 73.055,
              max_radius_km: 15,
              created_at: "2026-12-20 10:00:01",
            },
          ]);
        }
        if (url.endsWith("/api/health")) {
          return mockJson({
            status: "ok",
            llm_enabled: false,
            parser_default: "handwritten",
            rules_loaded: 12,
          });
        }
        return mockJson([]);
      }),
    );
  });

  it("renders sidebar nav links and live counters", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Layout wsStatus="open">
            <div>Page body</div>
          </Layout>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText("Dispatch console")).toBeInTheDocument();
    expect(screen.getByText("Live map")).toBeInTheDocument();
    expect(screen.getByText("Fleet & queue")).toBeInTheDocument();
    expect(screen.getByText("Live feed connected")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByTestId("counter-available")).toHaveTextContent("1");
      expect(screen.getByTestId("counter-active")).toHaveTextContent("1");
      expect(screen.getByTestId("counter-pending")).toHaveTextContent("1");
    });
  });

  it("shows disconnected status when WebSocket is closed", () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Layout wsStatus="closed">
            <div>Body</div>
          </Layout>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(screen.getByText("Feed disconnected")).toBeInTheDocument();
  });
});
