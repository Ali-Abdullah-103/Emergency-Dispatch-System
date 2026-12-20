/**
 * Regex-based tokenizer for EDL syntax highlighting (mirrors dsl/lexer.py).
 * Preserves whitespace and unknown characters verbatim so the highlight overlay
 * aligns character-for-character with the underlying textarea.
 */

export type EdlTokenKind =
  | "keyword"
  | "identifier"
  | "string"
  | "number"
  | "comment"
  | "operator"
  | "punctuation"
  | "whitespace"
  | "plain";

export interface EdlToken {
  kind: EdlTokenKind;
  text: string;
}

export const EDL_KEYWORDS: ReadonlySet<string> = new Set([
  // rule structure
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
  // boolean logic
  "AND",
  "OR",
  "NOT",
  "MATCHES",
  "true",
  "false",
  // domain words
  "km",
  "hospital",
  "unit",
]);

const TOKEN_PATTERN =
  /(#.*)|("(?:\\.|[^"\\])*")|(==|!=|>=|<=|>|<)|([0-9]+(?:\.[0-9]+)?)|([A-Za-z_][A-Za-z0-9_]*)|([:,.()])|(\s+)|(.)/g;

export function tokenizeEdlLine(line: string): EdlToken[] {
  const tokens: EdlToken[] = [];
  TOKEN_PATTERN.lastIndex = 0;

  let match: RegExpExecArray | null = TOKEN_PATTERN.exec(line);
  while (match !== null) {
    if (match[1] !== undefined) {
      tokens.push({ kind: "comment", text: match[1] });
    } else if (match[2] !== undefined) {
      tokens.push({ kind: "string", text: match[2] });
    } else if (match[3] !== undefined) {
      tokens.push({ kind: "operator", text: match[3] });
    } else if (match[4] !== undefined) {
      tokens.push({ kind: "number", text: match[4] });
    } else if (match[5] !== undefined) {
      const word = match[5];
      tokens.push({
        kind: EDL_KEYWORDS.has(word) ? "keyword" : "identifier",
        text: word,
      });
    } else if (match[6] !== undefined) {
      tokens.push({ kind: "punctuation", text: match[6] });
    } else if (match[7] !== undefined) {
      tokens.push({ kind: "whitespace", text: match[7] });
    } else if (match[8] !== undefined) {
      tokens.push({ kind: "plain", text: match[8] });
    }
    match = TOKEN_PATTERN.exec(line);
  }

  return tokens;
}
