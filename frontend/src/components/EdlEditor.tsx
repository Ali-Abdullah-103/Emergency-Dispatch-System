import { forwardRef, useImperativeHandle, useMemo, useRef } from "react";
import type { RuleError } from "../api/client";
import { tokenizeEdlLine, type EdlTokenKind } from "../edl/tokenizer";

export interface EdlEditorHandle {
  jumpTo: (line: number, col: number | null) => void;
}

interface EdlEditorProps {
  value: string;
  onChange: (next: string) => void;
  readOnly: boolean;
  errors: RuleError[];
  /** Accessible name of the text area (default "EDL source editor"). */
  label?: string;
}

const TOKEN_CLASS: Record<EdlTokenKind, string> = {
  keyword: "text-brand-700 font-semibold",
  identifier: "text-slate-800",
  string: "text-emerald-700",
  number: "text-amber-700",
  comment: "text-slate-400 italic",
  operator: "text-rose-700 font-medium",
  punctuation: "text-slate-500",
  whitespace: "",
  plain: "text-red-700 underline decoration-wavy",
};

function offsetForLineCol(
  source: string,
  line: number,
  col: number | null,
): number {
  const lines = source.split("\n");
  const clampedLine = Math.max(1, Math.min(line, lines.length));
  let offset = 0;
  for (let i = 0; i < clampedLine - 1; i += 1) {
    offset += (lines[i]?.length ?? 0) + 1;
  }
  const lineText = lines[clampedLine - 1] ?? "";
  const colOffset =
    col !== null ? Math.max(0, Math.min(col - 1, lineText.length)) : 0;
  return offset + colOffset;
}

export const EdlEditor = forwardRef<EdlEditorHandle, EdlEditorProps>(
  function EdlEditor(
    { value, onChange, readOnly, errors, label = "EDL source editor" },
    ref,
  ) {
    const textareaRef = useRef<HTMLTextAreaElement | null>(null);
    const overlayRef = useRef<HTMLPreElement | null>(null);
    const gutterRef = useRef<HTMLDivElement | null>(null);

    useImperativeHandle(ref, () => ({
      jumpTo(line: number, col: number | null) {
        const el = textareaRef.current;
        if (!el) {
          return;
        }
        const offset = offsetForLineCol(value, line, col);
        el.focus();
        el.setSelectionRange(offset, offset);
      },
    }));

    const lines = useMemo(() => value.split("\n"), [value]);
    const errorLines = useMemo(() => {
      const map = new Map<number, RuleError[]>();
      for (const err of errors) {
        const list = map.get(err.line) ?? [];
        list.push(err);
        map.set(err.line, list);
      }
      return map;
    }, [errors]);

    const handleScroll = () => {
      const ta = textareaRef.current;
      if (!ta) {
        return;
      }
      if (overlayRef.current) {
        overlayRef.current.scrollTop = ta.scrollTop;
        overlayRef.current.scrollLeft = ta.scrollLeft;
      }
      if (gutterRef.current) {
        gutterRef.current.scrollTop = ta.scrollTop;
      }
    };

    return (
      <div className="overflow-hidden rounded-md border border-slate-300 bg-white">
        <div className="flex h-[360px] font-mono text-[13px] leading-6">
          <div
            ref={gutterRef}
            aria-hidden="true"
            className="w-12 shrink-0 select-none overflow-hidden border-r border-slate-200 bg-slate-50 py-3 text-right"
          >
            {lines.map((_, idx) => {
              const lineNo = idx + 1;
              const lineErrs = errorLines.get(lineNo);
              return (
                <div
                  key={lineNo}
                  data-testid={lineErrs ? `error-line-${lineNo}` : undefined}
                  title={lineErrs?.map((e) => e.message).join("; ")}
                  className={`pr-2.5 tabular-nums ${
                    lineErrs
                      ? "bg-red-100 font-bold text-red-700"
                      : "text-slate-400"
                  }`}
                >
                  {lineNo}
                </div>
              );
            })}
          </div>

          <div className="relative flex-1 overflow-hidden bg-white">
            <pre
              ref={overlayRef}
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 m-0 overflow-hidden whitespace-pre p-3 font-mono text-[13px] leading-6"
            >
              {lines.map((line, idx) => {
                const lineNo = idx + 1;
                const hasError = errorLines.has(lineNo);
                const tokens = tokenizeEdlLine(line);
                return (
                  <div
                    key={lineNo}
                    className={
                      hasError
                        ? "bg-red-50/90 underline decoration-red-500 decoration-wavy underline-offset-2"
                        : undefined
                    }
                  >
                    {tokens.length === 0 ? (
                      "\n"
                    ) : (
                      tokens.map((tok, tIdx) => (
                        <span key={tIdx} className={TOKEN_CLASS[tok.kind]}>
                          {tok.text}
                        </span>
                      ))
                    )}
                  </div>
                );
              })}
            </pre>

            <textarea
              ref={textareaRef}
              aria-label={label}
              value={value}
              readOnly={readOnly}
              spellCheck={false}
              autoCapitalize="off"
              autoComplete="off"
              autoCorrect="off"
              wrap="off"
              onChange={(e) => onChange(e.target.value)}
              onScroll={handleScroll}
              className={`absolute inset-0 h-full w-full resize-none overflow-auto whitespace-pre bg-transparent p-3 font-mono text-[13px] leading-6 text-transparent caret-slate-900 focus:outline-none ${
                readOnly ? "cursor-default" : ""
              }`}
            />
          </div>
        </div>
      </div>
    );
  },
);
