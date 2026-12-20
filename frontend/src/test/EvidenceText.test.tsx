/**
 * Tests for EvidenceText highlighting.
 *
 * Partitions
 * ----------
 * spans : empty evidence · single span · multiple ordered spans ·
 *         overlapping span ignored · out-of-bounds span ignored ·
 *         boolean value rendered as true/false
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EvidenceText } from "../components/EvidenceText";

describe("EvidenceText", () => {
  it("renders plain text when there is no evidence", () => {
    render(<EvidenceText text="Minor incident" evidence={[]} />);
    expect(screen.getByTestId("evidence-text")).toHaveTextContent(
      "Minor incident",
    );
  });

  it("highlights matching spans with field = value tooltip", () => {
    const text = "Fire in Blue Area, trapped";
    render(
      <EvidenceText
        text={text}
        evidence={[
          { field: "type", value: "fire", start: 0, end: 4, text: "Fire" },
          {
            field: "location",
            value: "Blue Area",
            start: 8,
            end: 17,
            text: "Blue Area",
          },
          {
            field: "trapped",
            value: true,
            start: 19,
            end: 26,
            text: "trapped",
          },
        ]}
      />,
    );

    expect(screen.getByTitle("type = fire")).toHaveTextContent("Fire");
    expect(screen.getByTitle("location = Blue Area")).toHaveTextContent(
      "Blue Area",
    );
    expect(screen.getByTitle("trapped = true")).toHaveTextContent("trapped");
  });

  it("skips overlapping and out-of-bounds spans without duplicating text", () => {
    const text = "Fire in G-9";
    render(
      <EvidenceText
        text={text}
        evidence={[
          { field: "type", value: "fire", start: 0, end: 4, text: "Fire" },
          { field: "overlap", value: "x", start: 2, end: 6, text: "re i" },
          { field: "oob", value: "y", start: 0, end: 99, text: "too long" },
        ]}
      />,
    );

    expect(screen.getByTestId("evidence-text")).toHaveTextContent(
      "Fire in G-9",
    );
    expect(screen.queryByTitle("overlap = x")).not.toBeInTheDocument();
    expect(screen.queryByTitle("oob = y")).not.toBeInTheDocument();
  });
});
