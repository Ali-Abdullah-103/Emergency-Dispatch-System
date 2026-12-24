import { useState } from "react";
import {
  ApiError,
  type ApproveRuleResponse,
  type GateResult,
  type GenerationReport,
} from "../api/client";
import {
  useApproveRuleMutation,
  useGenerateRuleMutation,
  useHealth,
} from "../api/queries";
import { EdlEditor } from "./EdlEditor";
import { SparklesIcon } from "./Icons";

const GATE_LABEL: Record<GateResult["name"], string> = {
  parse: "Parse (hand-written + ANTLR)",
  validate: "Validate (all static checks)",
  trigger: "Trigger test",
  suite: "Regression suite",
};

const STATUS_CLASS: Record<GateResult["status"], string> = {
  passed: "border-emerald-200 bg-emerald-50 text-emerald-700",
  failed: "border-red-200 bg-red-50 text-red-700",
  skipped: "border-slate-200 bg-slate-50 text-slate-500",
};

const STATUS_ICON: Record<GateResult["status"], string> = {
  passed: "✓",
  failed: "✗",
  skipped: "–",
};

function noop() {
  // The candidate preview is read-only.
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.detail : fallback;
}

/**
 * AI rule assistant (spec §7.3, §11 page 4): plain-English policy -> candidate
 * EDL rule checked by four gates on the server. The Approve button is enabled
 * only when every gate passed; approval is always a human click.
 */
export function RuleAssistantPanel() {
  const { data: health } = useHealth();
  const generateMutation = useGenerateRuleMutation();
  const approveMutation = useApproveRuleMutation();

  const [policy, setPolicy] = useState("");
  const [report, setReport] = useState<GenerationReport | null>(null);
  const [approved, setApproved] = useState<ApproveRuleResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const llmEnabled = health?.llm_enabled === true;
  const canGenerate =
    llmEnabled && policy.trim().length > 0 && !generateMutation.isPending;
  const canApprove =
    report !== null &&
    report.all_passed &&
    !report.approved &&
    approved === null &&
    !approveMutation.isPending;

  const handleGenerate = async () => {
    setError(null);
    setApproved(null);
    setReport(null);
    try {
      setReport(await generateMutation.mutateAsync({ policy }));
    } catch (err) {
      setError(errorText(err, "Rule generation failed."));
    }
  };

  const handleApprove = async () => {
    if (report === null) {
      return;
    }
    setError(null);
    try {
      setApproved(await approveMutation.mutateAsync(report.generation_id));
    } catch (err) {
      setError(errorText(err, "Approval failed."));
    }
  };

  return (
    <section className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm">
      <div className="border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <SparklesIcon className="h-4 w-4 text-brand-600" />
          <h2 className="text-sm font-semibold text-slate-900">
            AI rule assistant
          </h2>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Describe a dispatch policy in plain English. The model proposes one
          EDL rule plus a triggering and a non-triggering test incident; the
          server checks it through four gates. A rule is added only when you
          approve it, and only to <code>approved_generated.edl</code>.
        </p>
      </div>

      <div className="space-y-4 p-5">
        {health !== undefined && !llmEnabled ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
            LLM features are off: no LLM provider is configured. Set{" "}
            <code>EDL_LLM_PROVIDER</code> and an API key (see the README) and
            restart the backend to use the assistant.
          </div>
        ) : null}

        <div className="space-y-2">
          <label
            htmlFor="rule-policy"
            className="block text-xs font-medium text-slate-700"
          >
            Policy
          </label>
          <textarea
            id="rule-policy"
            value={policy}
            onChange={(e) => setPolicy(e.target.value)}
            rows={3}
            maxLength={1000}
            placeholder="e.g. For fires in commercial buildings with 3 or more floors, send a ladder truck and notify the fire chief."
            className="w-full rounded-lg border border-slate-300 bg-slate-50/40 px-3.5 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:bg-white focus:outline-none focus:ring-3 focus:ring-brand-600/15"
          />
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => void handleGenerate()}
              disabled={!canGenerate}
              className="rounded-lg bg-brand-600 px-4 py-1.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {generateMutation.isPending ? "Generating…" : "Generate"}
            </button>
          </div>
        </div>

        {error ? (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700"
          >
            {error}
          </div>
        ) : null}

        {report ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span className="font-medium text-slate-700">
                  Candidate rule
                  {report.rule_name ? (
                    <span className="ml-1 font-mono">{report.rule_name}</span>
                  ) : null}
                </span>
                <span>
                  Attempts:{" "}
                  <span
                    data-testid="generation-attempts"
                    className="font-semibold"
                  >
                    {report.attempts}
                  </span>
                </span>
              </div>
              {report.candidate ? (
                <EdlEditor
                  value={report.candidate}
                  onChange={noop}
                  readOnly
                  errors={[]}
                  label="Generated rule preview"
                />
              ) : (
                <p className="rounded-lg border border-dashed border-slate-300 px-3 py-6 text-center text-xs text-slate-500">
                  The model returned no rule.
                </p>
              )}
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer font-medium">
                  Test incidents
                </summary>
                <pre className="mt-2 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[11px]">
                  {JSON.stringify(
                    {
                      trigger_incident: report.trigger_incident,
                      non_trigger_incident: report.non_trigger_incident,
                    },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </div>

            <div className="space-y-3">
              <ol className="space-y-2">
                {report.gates.map((g) => (
                  <li
                    key={g.name}
                    data-testid={`gate-${g.name}`}
                    className={`rounded-lg border px-3.5 py-2.5 text-xs ${STATUS_CLASS[g.status]}`}
                  >
                    <div className="flex items-center justify-between gap-2 font-medium">
                      <span>
                        {STATUS_ICON[g.status]} Gate {g.gate}:{" "}
                        {GATE_LABEL[g.name]}
                      </span>
                      <span className="uppercase tracking-wide">
                        {g.status}
                      </span>
                    </div>
                    {g.detail ? (
                      <p className="mt-1 break-words font-mono text-[11px] opacity-90">
                        {g.detail}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ol>

              <div className="flex items-center justify-between gap-3">
                <p className="text-xs text-slate-500">
                  {report.all_passed
                    ? "All four gates passed. Review the rule, then approve it."
                    : "Approval needs all four gates to pass."}
                </p>
                <button
                  type="button"
                  onClick={() => void handleApprove()}
                  disabled={!canApprove}
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                >
                  {approveMutation.isPending ? "Approving…" : "Approve"}
                </button>
              </div>

              {approved ? (
                <div
                  role="status"
                  className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-800"
                >
                  {`Rule ${approved.rule_name} approved: appended to ${approved.file}; ${approved.rules_loaded} rules now loaded.`}
                </div>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
