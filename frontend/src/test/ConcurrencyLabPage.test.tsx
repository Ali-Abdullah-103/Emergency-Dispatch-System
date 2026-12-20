/**
 * Tests for ConcurrencyLabPage.
 *
 * Partitions
 * ----------
 * controls     : executor toggle (safe/unsafe) · model toggle
 *                (shared_memory/message_passing) · sliders & seed
 * safe result  : big counter shows 0 in green, no conflicts table rows
 * unsafe result: big counter shows > 0 in red, conflict table populated
 * history chart: repeated runs add SVG bars; Clear history empties chart
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ConcurrencyLabPage } from "../pages/ConcurrencyLabPage";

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
      <ConcurrencyLabPage />
    </QueryClientProvider>,
  );
}

describe("ConcurrencyLabPage", () => {
  const sentBodies: Array<Record<string, unknown>> = [];

  beforeEach(() => {
    sentBodies.length = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith("/api/race/run") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as Record<string, unknown>;
          sentBodies.push(body);
          if (body.executor === "unsafe") {
            return jsonResp({
              threads: body.threads,
              incidents: body.incidents,
              fleet_size: body.fleet_size,
              executor: "unsafe",
              model: body.model,
              seed: body.seed,
              double_assignments: 2,
              db_double_assignments: 2,
              conflicts: [
                {
                  unit: "AMB-03",
                  incident_a: "INC-0001",
                  incident_b: "INC-0002",
                },
                {
                  unit: "FT-02",
                  incident_a: "INC-0003",
                  incident_b: "INC-0004",
                },
              ],
              shortfalls: 12,
              elapsed_ms: 95.4,
              errors: [],
            });
          }
          return jsonResp({
            threads: body.threads,
            incidents: body.incidents,
            fleet_size: body.fleet_size,
            executor: "safe",
            model: body.model,
            seed: body.seed,
            double_assignments: 0,
            db_double_assignments: 0,
            conflicts: [],
            shortfalls: 14,
            elapsed_ms: 112.1,
            errors: [],
          });
        }
        return jsonResp({});
      }),
    );
  });

  it("runs safe and unsafe experiments, displays conflicts, and updates history chart", async () => {
    const user = userEvent.setup();
    renderPage();

    // Run safe (default)
    await user.click(screen.getByRole("button", { name: "Run experiment" }));
    await waitFor(() => {
      expect(screen.getByTestId("double-assignment-count")).toHaveTextContent(
        "0",
      );
    });
    expect(screen.getByTestId("double-assignment-count")).toHaveClass(
      "text-emerald-700",
    );
    expect(sentBodies[0]).toMatchObject({
      executor: "safe",
      model: "shared_memory",
      threads: 8,
      incidents: 40,
      fleet_size: 12,
      seed: 0,
    });

    // Switch to unsafe + message passing and run again
    await user.click(screen.getByRole("button", { name: "Unsafe" }));
    await user.click(screen.getByRole("button", { name: "Message passing" }));
    await user.click(screen.getByRole("button", { name: "Run experiment" }));

    await waitFor(() => {
      expect(screen.getByTestId("double-assignment-count")).toHaveTextContent(
        "2",
      );
    });
    expect(screen.getByTestId("double-assignment-count")).toHaveClass(
      "text-red-700",
    );
    expect(sentBodies[1]).toMatchObject({
      executor: "unsafe",
      model: "message_passing",
    });

    const conflictsTable = screen.getByTestId("conflicts-table");
    expect(conflictsTable).toHaveTextContent("AMB-03");
    expect(conflictsTable).toHaveTextContent("INC-0001");
    expect(conflictsTable).toHaveTextContent("INC-0002");

    // History chart shows 2 runs
    expect(screen.getByTestId("race-chart")).toBeInTheDocument();
    expect(screen.getAllByTestId(/^chart-run-/)).toHaveLength(2);

    // Clear history removes chart
    await user.click(screen.getByRole("button", { name: "Clear history" }));
    expect(screen.queryByTestId("race-chart")).not.toBeInTheDocument();
  });
});
