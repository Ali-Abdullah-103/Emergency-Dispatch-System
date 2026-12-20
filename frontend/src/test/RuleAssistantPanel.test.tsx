/**
 * Tests for RuleAssistantPanel (AI rule assistant, spec §11 page 4).
 *
 * Partitions
 * ----------
 * LLM availability : llm_enabled=false (Generate disabled, notice shown) ·
 *                    llm_enabled=true (Generate enabled once a policy is typed)
 * policy input     : empty (Generate disabled) · non-empty
 * report           : a gate failed (checklist shows passed/failed/skipped,
 *                    attempts shown, candidate preview, Approve disabled) ·
 *                    all four gates passed (Approve enabled)
 * approve          : click calls POST /api/rules/generations/{id}/approve and
 *                    shows a confirmation · API error shown
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RuleAssistantPanel } from "../components/RuleAssistantPanel";

const CANDIDATE =
  'RULE commercial_fire PRIORITY 65:\n  WHEN incident.type == "fire"\n  DISPATCH 1 fire_truck WITH "ladder"\nEND\n';

function gates(statuses: string[]) {
  return ["parse", "validate", "trigger", "suite"].map((name, i) => ({
    gate: i + 1,
    name,
    status: statuses[i],
    detail: statuses[i] === "failed" ? `${name} problem here` : "",
  }));
}

function report(passed: boolean) {
  return {
    generation_id: 7,
    policy: "Ladder truck for commercial fires",
    candidate: CANDIDATE,
    rule_name: passed ? "commercial_fire" : null,
    trigger_incident: { type: "fire", building: "commercial", floors: 5 },
    non_trigger_incident: { type: "fire", building: "residential" },
    gates: passed
      ? gates(["passed", "passed", "passed", "passed"])
      : gates(["passed", "failed", "skipped", "skipped"]),
    attempts: passed ? 1 : 3,
    all_passed: passed,
    approved: false,
    status: passed ? "ready" : "failed",
  };
}

function jsonResp(data: unknown, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(data),
  });
}

function mockApi(opts: {
  llmEnabled: boolean;
  passed?: boolean;
  approveStatus?: number;
}) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/api/health")) {
      return jsonResp({
        status: "ok",
        llm_enabled: opts.llmEnabled,
        parser_default: "handwritten",
        rules_loaded: 12,
      });
    }
    if (url.endsWith("/api/rules/generate") && init?.method === "POST") {
      return jsonResp(report(opts.passed ?? true));
    }
    if (url.includes("/approve") && init?.method === "POST") {
      if (opts.approveStatus && opts.approveStatus !== 200) {
        return jsonResp({ detail: "already approved" }, opts.approveStatus);
      }
      return jsonResp({
        generation_id: 7,
        rule_name: "commercial_fire",
        file: "approved_generated.edl",
        rules_loaded: 13,
      });
    }
    return jsonResp({});
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RuleAssistantPanel />
    </QueryClientProvider>,
  );
}

describe("RuleAssistantPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("disables Generate and explains why when no LLM is configured", async () => {
    mockApi({ llmEnabled: false });
    renderPanel();
    expect(
      await screen.findByText(/no LLM provider is configured/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate" })).toBeDisabled();
  });

  it("keeps Generate disabled until a policy is typed", async () => {
    const user = userEvent.setup();
    mockApi({ llmEnabled: true });
    renderPanel();
    const generate = screen.getByRole("button", { name: "Generate" });
    await waitFor(() => {
      expect(screen.queryByText(/no LLM provider/i)).not.toBeInTheDocument();
    });
    expect(generate).toBeDisabled();
    await user.type(screen.getByLabelText("Policy"), "Ladder trucks");
    expect(generate).toBeEnabled();
  });

  it("shows the gate checklist, attempts and preview, and keeps Approve disabled on a failed gate", async () => {
    const user = userEvent.setup();
    mockApi({ llmEnabled: true, passed: false });
    renderPanel();
    await user.type(screen.getByLabelText("Policy"), "Ladder trucks");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();
    });
    await user.click(screen.getByRole("button", { name: "Generate" }));

    expect(await screen.findByTestId("gate-parse")).toHaveTextContent(/passed/i);
    expect(screen.getByTestId("gate-validate")).toHaveTextContent(/failed/i);
    expect(screen.getByTestId("gate-validate")).toHaveTextContent(
      "validate problem here",
    );
    expect(screen.getByTestId("gate-trigger")).toHaveTextContent(/skipped/i);
    expect(screen.getByTestId("gate-suite")).toHaveTextContent(/skipped/i);
    expect(screen.getByTestId("generation-attempts")).toHaveTextContent("3");
    const preview = screen.getByLabelText(
      "Generated rule preview",
    ) as HTMLTextAreaElement;
    expect(preview.value).toContain("RULE commercial_fire");
    expect(preview).toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  });

  it("enables Approve when all four gates pass and calls the approve endpoint", async () => {
    const user = userEvent.setup();
    const fetchMock = mockApi({ llmEnabled: true, passed: true });
    renderPanel();
    await user.type(screen.getByLabelText("Policy"), "Ladder trucks");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();
    });
    await user.click(screen.getByRole("button", { name: "Generate" }));

    const approve = await screen.findByRole("button", { name: "Approve" });
    await waitFor(() => {
      expect(approve).toBeEnabled();
    });
    for (const name of ["parse", "validate", "trigger", "suite"]) {
      expect(screen.getByTestId(`gate-${name}`)).toHaveTextContent(/passed/i);
    }
    await user.click(approve);

    expect(
      await screen.findByText(/commercial_fire approved/i),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(
        ([url, init]) =>
          String(url).endsWith("/api/rules/generations/7/approve") &&
          (init as RequestInit | undefined)?.method === "POST",
      ),
    ).toBe(true);
    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  });

  it("shows the API error when approval is refused", async () => {
    const user = userEvent.setup();
    mockApi({ llmEnabled: true, passed: true, approveStatus: 409 });
    renderPanel();
    await user.type(screen.getByLabelText("Policy"), "Ladder trucks");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate" })).toBeEnabled();
    });
    await user.click(screen.getByRole("button", { name: "Generate" }));
    const approve = await screen.findByRole("button", { name: "Approve" });
    await waitFor(() => {
      expect(approve).toBeEnabled();
    });
    await user.click(approve);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "already approved",
    );
  });
});
