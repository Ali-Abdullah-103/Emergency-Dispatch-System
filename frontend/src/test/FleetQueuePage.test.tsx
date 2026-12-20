/**
 * Tests for FleetQueuePage.
 *
 * Partitions
 * ----------
 * fleet filters  : all · by kind · by status
 * incidents      : Release and Discharge buttons trigger API calls & feedback
 * pending queue  : rendered oldest first · served flash banner shown
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FleetQueuePage } from "../pages/FleetQueuePage";

function jsonResp(data: unknown) {
  return Promise.resolve({
    ok: true,
    json: () => Promise.resolve(data),
  });
}

describe("FleetQueuePage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith("/api/fleet")) {
          return jsonResp([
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
              capabilities: ["ladder", "rescue"],
              station: "F-6",
              lat: 33.7294,
              lon: 73.075,
              status: "available",
              incident_id: null,
            },
          ]);
        }
        if (url.endsWith("/api/incidents")) {
          return jsonResp([
            {
              id: "INC-0001",
              payload: { type: "fire" },
              created_at: "2026-12-20 10:00:00",
              assigned_units: ["AMB-03"],
              hospital: {
                hospital_id: "H-PIMS",
                unit: "burns",
                discharged: false,
              },
            },
          ]);
        }
        if (url.endsWith("/api/pending")) {
          return jsonResp([
            {
              id: 1,
              incident_id: "INC-0005",
              kind: "ambulance",
              capability: "ALS",
              count_remaining: 1,
              lat: 33.71,
              lon: 73.055,
              max_radius_km: 15,
              created_at: "2026-12-20 10:00:01.000",
            },
            {
              id: 2,
              incident_id: "INC-0006",
              kind: "ambulance",
              capability: "ALS",
              count_remaining: 1,
              lat: 33.71,
              lon: 73.055,
              max_radius_km: 15,
              created_at: "2026-12-20 10:00:02.000",
            },
          ]);
        }
        if (url.endsWith("/release") && init?.method === "POST") {
          return jsonResp({
            incident_id: "INC-0001",
            released: ["AMB-03"],
            served: [
              {
                request_id: 1,
                incident_id: "INC-0005",
                resource_id: "AMB-03",
                kind: "ambulance",
                capability: "ALS",
                distance_km: 0,
                remaining: 0,
              },
            ],
            cancelled: [],
          });
        }
        if (url.endsWith("/discharge") && init?.method === "POST") {
          return jsonResp({
            incident_id: "INC-0001",
            discharged: true,
            bed: {
              incident_id: "INC-0001",
              hospital_id: "H-PIMS",
              unit: "burns",
            },
          });
        }
        return jsonResp([]);
      }),
    );
  });

  it("filters fleet rows, shows FCFS queue order and served flash, and runs release/discharge", async () => {
    const user = userEvent.setup();
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <FleetQueuePage
          servedFlashes={[
            {
              requestId: 1,
              incidentId: "INC-0005",
              unit: "AMB-03",
              remaining: 0,
              timestamp: Date.now(),
            },
          ]}
        />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("unit-row-AMB-03")).toBeInTheDocument();
      expect(screen.getByTestId("unit-row-FT-01")).toBeInTheDocument();
    });

    // Pending queue is oldest first and shows served flash banner
    const rows = screen
      .getByTestId("pending-table")
      .querySelectorAll("tbody tr");
    expect(rows[0]).toHaveTextContent("INC-0005");
    expect(rows[1]).toHaveTextContent("INC-0006");
    expect(screen.getByTestId("served-flash")).toHaveTextContent("AMB-03");

    // Filter fleet by kind
    await user.selectOptions(
      screen.getByLabelText("Filter by kind"),
      "ambulance",
    );
    expect(screen.getByTestId("unit-row-AMB-03")).toBeInTheDocument();
    expect(screen.queryByTestId("unit-row-FT-01")).not.toBeInTheDocument();

    // Release and discharge
    await user.click(screen.getByRole("button", { name: "Release" }));
    expect(
      await screen.findByText(/Released 1 unit\(s\) from INC-0001/),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Discharge" }));
    expect(
      await screen.findByText(/bed returned to H-PIMS \(burns\)/),
    ).toBeInTheDocument();
  });
});
