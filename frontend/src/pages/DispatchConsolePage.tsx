import { useMemo, useState } from "react";
import { Link, useInRouterContext } from "react-router-dom";
import { ApiError, type DispatchResult, type Evidence } from "../api/client";
import {
  useDispatchMutation,
  useExtractMutation,
  useHealth,
  usePlaces,
  useRules,
} from "../api/queries";
import { EvidenceText } from "../components/EvidenceText";
import { MapPinIcon, SparklesIcon } from "../components/Icons";
import { IncidentForm } from "../components/IncidentForm";
import {
  draftFromExtraction,
  draftToIncidentIn,
  type IncidentDraft,
} from "../components/incidentDraft";
import { ResultPanel } from "../components/ResultPanel";

const SAMPLE_TEXT =
  "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped";

const QUICK_SCENARIOS = [
  {
    label: "Cardiac · F-7",
    text: "Elderly man collapsed with suspected cardiac arrest in F-7 Markaz",
  },
  {
    label: "Crash · G-9",
    text: "Multi-car crash in G-9, three people injured",
  },
  {
    label: "Gas leak · I-9",
    text: "Chemical gas leak in an industrial warehouse in I-9, 1 person injured",
  },
];

export function DispatchConsolePage() {
  const inRouter = useInRouterContext();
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
      <header className="flex flex-wrap items-end justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Dispatch console
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Describe an emergency in plain English. The engine extracts
            structured facts, evaluates EDL rules, and assigns the nearest
            available units.
          </p>
        </div>

        <div className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 shadow-2xs">
          <SparklesIcon className="h-3.5 w-3.5 text-brand-600" />
          <span>{llmEnabled ? "LLM + Rule Engine" : "Rule Engine Active"}</span>
        </div>
      </header>

      <form
        onSubmit={handleExtract}
        className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
          <label
            htmlFor="emergency-input"
            className="text-sm font-semibold text-slate-900"
          >
            Operator report
          </label>

          <div
            className="inline-flex rounded-lg border border-slate-300 bg-slate-100/80 p-0.5 text-xs"
            role="group"
            aria-label="Extractor mode"
          >
            <button
              type="button"
              onClick={() => setExtractor("rules")}
              className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                extractor === "rules"
                  ? "bg-white text-brand-700 shadow-2xs"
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
              className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                !llmEnabled
                  ? "cursor-not-allowed text-slate-400"
                  : extractor === "llm"
                    ? "bg-white text-brand-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
              }`}
            >
              LLM
            </button>
          </div>
        </div>

        <div className="p-5">
          <textarea
            id="emergency-input"
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g. Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped"
            className="w-full rounded-lg border border-slate-300 bg-slate-50/40 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 transition-colors focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-3 focus:ring-brand-600/15"
          />

          {extractError ? (
            <div
              role="alert"
              className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700"
            >
              {extractError}
            </div>
          ) : null}

          <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setText(SAMPLE_TEXT)}
                className="rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700 transition-colors hover:bg-brand-100"
              >
                Use §1.1 example sentence
              </button>
              {QUICK_SCENARIOS.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => setText(preset.text)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600 transition-colors hover:border-slate-300 hover:bg-slate-100 hover:text-slate-900"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <button
              type="submit"
              disabled={!text.trim() || extractMutation.isPending}
              className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-medium text-white shadow-xs transition-all hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none"
            >
              {extractMutation.isPending ? "Extracting…" : "Extract"}
            </button>
          </div>
        </div>
      </form>

      {extractedText !== null ? (
        <section className="rounded-xl border border-slate-200/90 bg-white p-5 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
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
        <div className="space-y-3">
          <ResultPanel result={result} rulePriorities={rulePriorities} />
          {inRouter && result.assignments.length > 0 ? (
            <div className="flex justify-end">
              <Link
                to="/map"
                className="inline-flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-4 py-2 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100"
              >
                <MapPinIcon className="h-3.5 w-3.5" />
                Track dispatched units on Live Map →
              </Link>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
