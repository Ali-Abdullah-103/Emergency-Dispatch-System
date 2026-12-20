/**
 * Tests for AstTree rendering and AST equality helper.
 *
 * Partitions
 * ----------
 * astsEqual : identical trees · different literal/line · null vs node
 * rendering : null (empty message) · Program -> Rule -> And / Compare /
 *             Matches / Not / Field / Literal / Dispatch / Route / notify
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { AstNode } from "../api/schema";
import { AstTree } from "../components/AstTree";
import { astsEqual } from "../edl/ast";

const SAMPLE_AST: AstNode = {
  type: "Program",
  rules: [
    {
      type: "Rule",
      name: "hazmat_spill",
      priority: 95,
      line: 1,
      condition: {
        type: "And",
        left: {
          type: "Matches",
          target: { type: "Field", path: ["incident", "description"], line: 2 },
          pattern: "gas|chemical",
        },
        right: {
          type: "Not",
          operand: {
            type: "Compare",
            op: "==",
            left: { type: "Field", path: ["incident", "armed"], line: 2 },
            right: { type: "Literal", value: true },
          },
        },
      },
      dispatch: {
        type: "Dispatch",
        requests: [
          { type: "ResourceRequest", count: 1, kind: "fire_truck", capability: "hazmat" },
        ],
      },
      within_km: 12,
      route: { type: "Route", unit: "general" },
      fallback_km: 25,
      notify: ["hazmat_team"],
    },
  ],
};

describe("AstTree", () => {
  it("compares ASTs deeply for equality", () => {
    const clone = structuredClone(SAMPLE_AST);
    expect(astsEqual(SAMPLE_AST, clone)).toBe(true);
    expect(astsEqual(SAMPLE_AST, null)).toBe(false);

    const modified = structuredClone(SAMPLE_AST);
    if (
      modified.type === "Program" &&
      modified.rules[0] &&
      modified.rules[0].type === "Rule"
    ) {
      modified.rules[0].line = 99;
    }
    expect(astsEqual(SAMPLE_AST, modified)).toBe(false);
  });

  it("renders Program, Rule, expressions, dispatch, route, and notify nodes", () => {
    render(<AstTree node={SAMPLE_AST} />);
    const tree = screen.getByTestId("ast-tree");
    expect(tree).toHaveTextContent("hazmat_spill");
    expect(tree).toHaveTextContent("priority=95");
    expect(tree).toHaveTextContent("line 1");
    expect(tree).toHaveTextContent("Matches");
    expect(tree).toHaveTextContent("gas|chemical");
    expect(tree).toHaveTextContent("fire_truck");
    expect(tree).toHaveTextContent("hazmat_team");
  });

  it("shows empty notice when node is null", () => {
    render(<AstTree node={null} />);
    expect(screen.getByText(/No AST available/i)).toBeInTheDocument();
  });
});
