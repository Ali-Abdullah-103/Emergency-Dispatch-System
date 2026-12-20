import type { AstNode } from "../api/schema";

export function astsEqual(a: AstNode | null, b: AstNode | null): boolean {
  if (a === null || b === null) {
    return a === b;
  }
  return JSON.stringify(a) === JSON.stringify(b);
}
