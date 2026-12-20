import { useMemo, useState } from "react";
import { ApiError, type DispatchResult, type Evidence } from "../api/client";
import {
  useDispatchMutation,
  useExtractMutation,
  useHealth,
  usePlaces,
  useRules,
} from "../api/queries";
import { EvidenceText } from "../components/EvidenceText";
import { IncidentForm } from "../components/IncidentForm";
import {
  draftFromExtraction,
  draftToIncidentIn,
  type IncidentDraft,
} from "../components/incidentDraft";
import { ResultPanel } from "../components/ResultPanel";

const SAMPLE_TEXT =
  "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped";

export function DispatchConsolePage() {
  const [text, setText] = useState("");
  const [extractor, setExtractor] = useState<"rules" | "llm">("rules");
  const [extractedText, setExtractedText] = useState<string | null>(null);
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [draft, setDraft] = useState<IncidentDraft | null>(null);
  const [result, setResult] = useState<DispatchResult | null>(null);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [dispatchError, setDispatchError] = useState<string | null>(null);

  const { data: health } = useHealth();
  const { data: places = [] } = usePlaces();
  const { data: rulesData } = useRules();
  const extractMutation = useExtractMutation();
  const dispatchMutation = useDispatchMutation();

  const llmEnabled = health?.llm_enabled ?? false;

  const rulePriorities = useMemo(() => {
    const map: Record<string, number> = {};
    for (const file of rulesData?.files ?? []) {
      for (const rule of file.rules) {
        map[rule.name] = rule.priority;
      }
    }
    return map;
  }, [rulesData]);

  const handleExtract = async (event: React.FormEvent) => {
    event.preventDefault();
    setExtractError(null);
    setDispatchError(null);
    setResult(null);
    try {
      const response = await extractMutation.mutateAsync({ text, extractor });
      setExtractedText(text);
      setEvidence(response.evidence);
      setDraft(draftFromExtraction(text, response.fields));
    } catch (err) {
      setExtractError(
        err instanceof ApiError ? err.detail : "Failed to extract incident.",
      );
    }
  };

  const handleDispatch = async () => {
    if (!draft) {
      return;
    }
    setDispatchError(null);
    try {
      const res = await dispatchMutation.mutateAsync(draftToIncidentIn(draft));
      setResult(res);
    } catch (err) {
      setDispatchError(
        err instanceof ApiError ? err.detail : "Dispatch request failed.",
      );
    }
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">
          Dispatch console
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Describe an emergency in plain English. The backend extracts structured
          facts, evaluates EDL rules, and assigns the nearest available units.
        </p>
      </header>

      <form
        onSubmit={handleExtract}
        className="rounded-md border border-slate-200 bg-white p-5"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <label
            htmlFor="emergency-input"
            className="text-sm font-semibold text-slate-900"
          >
            Operator report
          </label>

          <div
            className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs"
            role="group"
            aria-label="Extractor mode"
          >
            <button
              type="button"
              onClick={() => setExtractor("rules")}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                extractor === "rules"
                  ? "bg-white text-brand-700 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Rules
            </button>
            <button
              type="button"
              disabled={!llmEnabled}
              title={
                llmEnabled
                  ? "Use configured LLM extractor"
                  : "LLM features not configured (available in M10)"
              }
              onClick={() => setExtractor("llm")}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                !llmEnabled
                  ? "cursor-not-allowed text-slate-400"
                  : extractor === "llm"
                    ? "bg-white text-brand-700 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
              }`}
            >
              LLM
            </button>
          </div>
        </div>

        <textarea
          id="emergency-input"
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped"
          className="w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-600/20"
        />

        {extractError ? (
          <div
            role="alert"
            className="mt-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {extractError}
          </div>
        ) : null}

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setText(SAMPLE_TEXT)}
            className="text-xs font-medium text-brand-700 hover:underline"
          >
            Use §1.1 example sentence
          </button>

          <button
            type="submit"
            disabled={!text.trim() || extractMutation.isPending}
            className="rounded bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {extractMutation.isPending ? "Extracting…" : "Extract"}
          </button>
        </div>
      </form>

      {extractedText !== null ? (
        <section className="rounded-md border border-slate-200 bg-white p-5">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Evidence highlights
            </h2>
            <span className="text-xs text-slate-500">
              Hover a highlighted phrase to inspect the extracted field.
            </span>
          </div>
          <EvidenceText text={extractedText} evidence={evidence} />
        </section>
      ) : null}

      {draft ? (
        <IncidentForm
          draft={draft}
          places={places}
          onChange={setDraft}
          onDispatch={handleDispatch}
          dispatching={dispatchMutation.isPending}
          errorMessage={dispatchError}
        />
      ) : null}

      {result ? (
        <ResultPanel result={result} rulePriorities={rulePriorities} />
      ) : null}
    </div>
  );
}
