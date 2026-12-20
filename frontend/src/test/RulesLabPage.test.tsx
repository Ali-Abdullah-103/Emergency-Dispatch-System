/**
 * Tests for RulesLabPage.
 *
 * Partitions
 * ----------
 * buffers        : dispatch_rules.edl (read-only) · scratch buffer (editable)
 * validate valid : both handwritten & antlr valid with identical ASTs -> badge
 *                  "ASTs identical ✓"
 * syntax error   : line & col shown; clicking error moves editor selection;
 *                  line marker rendered
 * semantic error : col=null, rule shown
 * AI assistant   : rule assistant panel mounted (details in
 *                  RuleAssistantPanel.test.tsx)
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RulesLabPage } from "../pages/RulesLabPage";

const RULE_SRC =
  'RULE demo PRIORITY 50:\n  WHEN incident.type == "fire"\n  DISPATCH 1 fire_truck\nEND\n';

const VALID_AST = {
  type: "Program",
  rules: [
    {
      type: "Rule",
      name: "demo",
      priority: 50,
      line: 1,
      condition: {
        type: "Compare",
        op: "==",
        left: { type: "Field", path: ["incident", "type"], line: 2 },
        right: { type: "Literal", value: "fire" },
      },
      dispatch: {
        type: "Dispatch",
        requests: [
          {
            type: "ResourceRequest",
            count: 1,
            kind: "fire_truck",
            capability: null,
          },
        ],
      },
      within_km: null,
      route: null,
      fallback_km: null,
      notify: [],
    },
  ],
};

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
      <RulesLabPage />
    </QueryClientProvider>,
  );
}

describe("RulesLabPage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url.endsWith("/api/rules")) {
          return jsonResp({
            files: [
              {
                name: "dispatch_rules.edl",
                path: "rules/dispatch_rules.edl",
                readonly: true,
                source: RULE_SRC,
                rules: [
                  {
                    name: "demo",
                    priority: 50,
                    line: 1,
                    has_dispatch: true,
                    within_km: null,
                    fallback_km: null,
                    route_unit: null,
                    has_route: false,
                    notify: [],
                  },
                ],
              },
            ],
          });
        }
        if (url.endsWith("/api/rules/validate") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as {
            source: string;
            parser: "handwritten" | "antlr";
          };
          if (body.source.includes("BROKEN")) {
            return jsonResp({
              valid: false,
              parser: body.parser,
              errors: [
                {
                  line: 2,
                  col: 3,
                  message: "expected ':', got 'WHEN'",
                  rule: null,
                },
              ],
              ast: null,
            });
          }
          if (body.source.includes("wings")) {
            return jsonResp({
              valid: false,
              parser: body.parser,
              errors: [
                {
                  line: 1,
                  col: null,
                  message: "unknown capability 'wings'",
                  rule: "bad_cap",
                },
              ],
              ast: VALID_AST,
            });
          }
          return jsonResp({
            valid: true,
            parser: body.parser,
            errors: [],
            ast: VALID_AST,
          });
        }
        return jsonResp({});
      }),
    );
  });

  it("loads dispatch_rules.edl read-only and shows identical AST badge on validate", async () => {
    const user = userEvent.setup();
    renderPage();

    const textarea = (await screen.findByLabelText(
      "EDL source editor",
    )) as HTMLTextAreaElement;
    await waitFor(() => {
      expect(textarea.value).toContain("RULE demo");
    });
    expect(textarea).toHaveAttribute("readonly");

    await user.click(screen.getByRole("button", { name: "Validate" }));
    expect(await screen.findByTestId("ast-match-badge")).toHaveTextContent(
      "ASTs identical ✓",
    );
    expect(screen.getByTestId("ast-tree")).toHaveTextContent("demo");
    expect(
      screen.getByRole("heading", { name: "AI rule assistant" }),
    ).toBeInTheDocument();
  });

  it("reports syntax errors at exact line/col and marks the editor line", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("button", { name: "Scratch buffer" }));
    const textarea = screen.getByLabelText(
      "EDL source editor",
    ) as HTMLTextAreaElement;
    expect(textarea).not.toHaveAttribute("readonly");

    await user.clear(textarea);
    await user.type(textarea, "RULE BROKEN\n  WHEN incident.trapped\nEND");
    await user.click(screen.getByRole("button", { name: "Validate" }));

    const errBtn = await screen.findByRole("button", {
      name: /Line 2, col 3/i,
    });
    expect(errBtn).toBeInTheDocument();
    expect(screen.getByTestId("error-line-2")).toBeInTheDocument();

    await user.click(errBtn);
    // Selection should jump to line 2, col 3 (offset = "RULE BROKEN\n".length + 2)
    expect(textarea.selectionStart).toBe("RULE BROKEN\n".length + 2);
  });

  it("reports semantic validation errors with rule name and no column", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("button", { name: "Scratch buffer" }));
    const textarea = screen.getByLabelText("EDL source editor");
    await user.clear(textarea);
    await user.type(textarea, 'RULE bad_cap:\n  DISPATCH 1 ambulance WITH "wings"\nEND');
    await user.click(screen.getByRole("button", { name: "Validate" }));

    const errorsList = await screen.findByTestId("validation-errors");
    expect(errorsList).toHaveTextContent(/unknown capability 'wings'/i);
    expect(errorsList).toHaveTextContent("bad_cap");
    expect(errorsList).toHaveTextContent("Line 1");
    expect(errorsList).not.toHaveTextContent("col ");
  });
});
