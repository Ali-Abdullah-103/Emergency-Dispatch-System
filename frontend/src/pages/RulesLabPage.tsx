import { useEffect, useRef, useState } from "react";
import { ApiError, type RuleValidateResponse } from "../api/client";
import { useRules, useValidateRulesMutation } from "../api/queries";
import { AstTree } from "../components/AstTree";
import { astsEqual } from "../edl/ast";
import { EdlEditor, type EdlEditorHandle } from "../components/EdlEditor";

const STARTER_RULE = `RULE custom_example PRIORITY 40:
  WHEN incident.type == "fire" AND incident.injured >= 1
  DISPATCH 1 ambulance WITH "ALS", 1 fire_truck
  WITHIN 10 km
  NOTIFY "supervisor"
END
`;

type BufferMode = "file" | "scratch";
type ParserChoice = "handwritten" | "antlr";

export function RulesLabPage() {
  const { data: rulesData } = useRules();
  const validateMutation = useValidateRulesMutation();
  const editorRef = useRef<EdlEditorHandle | null>(null);

  const mainFile = rulesData?.files[0] ?? null;

  const [bufferMode, setBufferMode] = useState<BufferMode>("file");
  const [scratchSource, setScratchSource] = useState(STARTER_RULE);
  const [parser, setParser] = useState<ParserChoice>("handwritten");
  const [hwResult, setHwResult] = useState<RuleValidateResponse | null>(null);
  const [antlrResult, setAntlrResult] = useState<RuleValidateResponse | null>(
    null,
  );
  const [validateError, setValidateError] = useState<string | null>(null);

  useEffect(() => {
    setHwResult(null);
    setAntlrResult(null);
    setValidateError(null);
  }, [bufferMode]);

  const activeSource =
    bufferMode === "file" ? (mainFile?.source ?? "") : scratchSource;
  const activeResult = parser === "handwritten" ? hwResult : antlrResult;
  const astMatch =
    hwResult !== null && antlrResult !== null && hwResult.ast && antlrResult.ast
      ? astsEqual(hwResult.ast, antlrResult.ast)
      : null;

  const handleValidate = async () => {
    setValidateError(null);
    try {
      const [hw, an] = await Promise.all([
        validateMutation.mutateAsync({
          source: activeSource,
          parser: "handwritten",
        }),
        validateMutation.mutateAsync({
          source: activeSource,
          parser: "antlr",
        }),
      ]);
      setHwResult(hw);
      setAntlrResult(an);
    } catch (err) {
      setValidateError(
        err instanceof ApiError ? err.detail : "Validation request failed.",
      );
    }
  };

  const handleCopyToScratch = () => {
    if (mainFile) {
      setScratchSource(mainFile.source);
    }
    setBufferMode("scratch");
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">Rules lab</h1>
        <p className="mt-1 text-sm text-slate-500">
          Inspect the active EDL rules, experiment in a scratch buffer, check
          syntax/static errors at line and column, and compare the handwritten
          and ANTLR ASTs.
        </p>
      </header>

      <section className="space-y-4 rounded-md border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs"
            role="group"
            aria-label="Rule buffer"
          >
            <button
              type="button"
              onClick={() => setBufferMode("file")}
              className={`rounded px-3 py-1 font-medium transition-colors ${
                bufferMode === "file"
                  ? "bg-white text-brand-700 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {mainFile?.name ?? "dispatch_rules.edl"} (read-only)
            </button>
            <button
              type="button"
              onClick={() => setBufferMode("scratch")}
              className={`rounded px-3 py-1 font-medium transition-colors ${
                bufferMode === "scratch"
                  ? "bg-white text-brand-700 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Scratch buffer
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {bufferMode === "file" && mainFile ? (
              <button
                type="button"
                onClick={handleCopyToScratch}
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Copy to scratch
              </button>
            ) : null}

            <div
              className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs"
              role="group"
              aria-label="Parser selection"
            >
              {(["handwritten", "antlr"] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setParser(p)}
                  className={`rounded px-2.5 py-1 font-medium transition-colors ${
                    parser === p
                      ? "bg-white text-brand-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {p === "handwritten" ? "Handwritten" : "ANTLR"}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={handleValidate}
              disabled={validateMutation.isPending || !activeSource.trim()}
              className="rounded bg-brand-600 px-4 py-1.5 text-xs font-medium text-white transition-colors hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {validateMutation.isPending ? "Validating…" : "Validate"}
            </button>
          </div>
        </div>

        <EdlEditor
          ref={editorRef}
          value={activeSource}
          onChange={setScratchSource}
          readOnly={bufferMode === "file"}
          errors={activeResult?.errors ?? []}
        />

        {validateError ? (
          <div
            role="alert"
            className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {validateError}
          </div>
        ) : null}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-md border border-slate-200 bg-white p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              Validation results ({parser})
            </h2>
            {activeResult ? (
              activeResult.valid ? (
                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                  Valid
                </span>
              ) : (
                <span className="rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-xs font-medium text-red-700">
                  {activeResult.errors.length} error(s)
                </span>
              )
            ) : null}
          </div>

          {!activeResult ? (
            <p className="text-xs text-slate-500">
              Click Validate to run both parsers and static checks.
            </p>
          ) : activeResult.errors.length === 0 ? (
            <p className="text-sm text-emerald-700">
              No syntax or semantic errors found.
            </p>
          ) : (
            <ul className="space-y-2" data-testid="validation-errors">
              {activeResult.errors.map((err, idx) => (
                <li key={idx}>
                  <button
                    type="button"
                    onClick={() => editorRef.current?.jumpTo(err.line, err.col)}
                    className="w-full rounded border border-red-200 bg-red-50/70 px-3 py-2 text-left text-xs text-red-800 hover:bg-red-100/70"
                  >
                    <span className="tabular-nums font-mono font-semibold">
                      Line {err.line}
                      {err.col !== null ? `, col ${err.col}` : ""}
                    </span>
                    {err.rule ? (
                      <span className="ml-2 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                        {err.rule}
                      </span>
                    ) : null}
                    <div className="mt-0.5 text-red-700">{err.message}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-md border border-slate-200 bg-white p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              AST view ({parser})
            </h2>
            {astMatch !== null ? (
              <span
                data-testid="ast-match-badge"
                className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                  astMatch
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                    : "border-amber-200 bg-amber-50 text-amber-800"
                }`}
              >
                {astMatch ? "ASTs identical ✓" : "AST mismatch"}
              </span>
            ) : null}
          </div>

          <AstTree node={activeResult?.ast ?? null} />
        </section>
      </div>

      <section className="rounded-md border border-dashed border-slate-300 bg-slate-50/80 px-5 py-4">
        <h2 className="text-sm font-semibold text-slate-700">
          AI rule assistant
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Plain-English policy to verified EDL rule generation arrives in
          Milestone M11 (the backend endpoints currently return HTTP 501).
        </p>
      </section>
    </div>
  );
}
