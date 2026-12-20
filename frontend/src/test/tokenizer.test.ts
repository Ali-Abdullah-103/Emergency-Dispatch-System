/**
 * Tests for the regex-based EDL tokenizer (src/edl/tokenizer.ts).
 *
 * Partitions
 * ----------
 * keywords   : every keyword from dsl/lexer.py classified as "keyword"
 * identifiers: words not in KEYWORDS classified as "identifier"
 * strings    : double-quoted literals (incl. escaped quotes)
 * numbers    : integer and decimal literals
 * comments   : '#' to end of line
 * operators  : ==, !=, >=, <=, >, <
 * punct      : :, ,, ., (, )
 * whitespace : preserved verbatim so overlay matches textarea character-for-character
 */
import { describe, expect, it } from "vitest";
import { EDL_KEYWORDS, tokenizeEdlLine } from "../edl/tokenizer";

describe("tokenizeEdlLine", () => {
  it("recognizes every EDL keyword from dsl/lexer.py", () => {
    const expected = [
      "RULE",
      "PRIORITY",
      "WHEN",
      "DISPATCH",
      "WITH",
      "WITHIN",
      "ROUTE",
      "TO",
      "FALLBACK",
      "RADIUS",
      "NOTIFY",
      "END",
      "AND",
      "OR",
      "NOT",
      "MATCHES",
      "true",
      "false",
      "km",
      "hospital",
      "unit",
    ];
    for (const kw of expected) {
      expect(EDL_KEYWORDS.has(kw)).toBe(true);
      const tokens = tokenizeEdlLine(kw);
      expect(tokens).toEqual([{ kind: "keyword", text: kw }]);
    }
  });

  it("tokenizes a rule clause preserving exact text", () => {
    const line = '  DISPATCH 2 fire_truck WITH "ladder" # ladder trucks';
    const tokens = tokenizeEdlLine(line);
    expect(tokens.map((t) => t.text).join("")).toBe(line);
    expect(tokens).toContainEqual({ kind: "keyword", text: "DISPATCH" });
    expect(tokens).toContainEqual({ kind: "number", text: "2" });
    expect(tokens).toContainEqual({ kind: "identifier", text: "fire_truck" });
    expect(tokens).toContainEqual({ kind: "keyword", text: "WITH" });
    expect(tokens).toContainEqual({ kind: "string", text: '"ladder"' });
    expect(tokens).toContainEqual({
      kind: "comment",
      text: "# ladder trucks",
    });
  });

  it("tokenizes operators, decimals, punctuation, and identifiers", () => {
    const line = "incident.injured >= 3.5 AND (incident.trapped == true)";
    const tokens = tokenizeEdlLine(line);
    expect(tokens.map((t) => t.text).join("")).toBe(line);
    expect(tokens).toContainEqual({ kind: "operator", text: ">=" });
    expect(tokens).toContainEqual({ kind: "operator", text: "==" });
    expect(tokens).toContainEqual({ kind: "number", text: "3.5" });
    expect(tokens).toContainEqual({ kind: "punctuation", text: "." });
    expect(tokens).toContainEqual({ kind: "punctuation", text: "(" });
    expect(tokens).toContainEqual({ kind: "punctuation", text: ")" });
  });

  it("treats unknown characters as plain text without losing content", () => {
    const line = "RULE @bad";
    const tokens = tokenizeEdlLine(line);
    expect(tokens.map((t) => t.text).join("")).toBe(line);
    expect(tokens).toContainEqual({ kind: "plain", text: "@" });
  });
});
