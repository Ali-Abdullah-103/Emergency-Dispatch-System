import { useState } from "react";
import { ApiError, type RaceReport } from "../api/client";
import { useRunRaceMutation } from "../api/queries";
import { RaceChart } from "../components/RaceChart";

type ExecutorChoice = "safe" | "unsafe";
type ModelChoice = "shared_memory" | "message_passing";

export function ConcurrencyLabPage() {
  const [threads, setThreads] = useState(8);
  const [incidents, setIncidents] = useState(40);
  const [fleetSize, setFleetSize] = useState(12);
  const [seed, setSeed] = useState(0);
  const [executor, setExecutor] = useState<ExecutorChoice>("safe");
  const [model, setModel] = useState<ModelChoice>("shared_memory");
  const [history, setHistory] = useState<RaceReport[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const raceMutation = useRunRaceMutation();
  const latest = history[history.length - 1] ?? null;

  const handleRun = async () => {
    setErrorMessage(null);
    try {
      const report = await raceMutation.mutateAsync({
        threads,
        incidents,
        fleet_size: fleetSize,
        executor,
        model,
        seed,
      });
      setHistory((prev) => [...prev, report]);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.detail : "Race experiment failed.",
      );
    }
  };

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-semibold text-slate-900">
          Concurrency lab
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Compare the safe transactional executor against the deliberately racy
          unsafe executor across shared-memory and message-passing models.
        </p>
      </header>

      <section className="space-y-5 rounded-md border border-slate-200 bg-white p-5">
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          <label className="block text-xs font-medium text-slate-700">
            <div className="mb-1 flex justify-between">
              <span>Threads</span>
              <span className="tabular-nums font-mono font-semibold text-slate-900">
                {threads}
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={64}
              value={threads}
              onChange={(e) => setThreads(Number(e.target.value))}
              className="w-full accent-brand-600"
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            <div className="mb-1 flex justify-between">
              <span>Incidents</span>
              <span className="tabular-nums font-mono font-semibold text-slate-900">
                {incidents}
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={200}
              value={incidents}
              onChange={(e) => setIncidents(Number(e.target.value))}
              className="w-full accent-brand-600"
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            <div className="mb-1 flex justify-between">
              <span>Fleet size</span>
              <span className="tabular-nums font-mono font-semibold text-slate-900">
                {fleetSize}
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={100}
              value={fleetSize}
              onChange={(e) => setFleetSize(Number(e.target.value))}
              className="w-full accent-brand-600"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-end justify-between gap-4 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-end gap-5">
            <div>
              <div className="mb-1 text-xs font-medium text-slate-700">
                Executor
              </div>
              <div
                className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs"
                role="group"
                aria-label="Executor mode"
              >
                <button
                  type="button"
                  onClick={() => setExecutor("safe")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    executor === "safe"
                      ? "bg-white text-emerald-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Safe
                </button>
                <button
                  type="button"
                  onClick={() => setExecutor("unsafe")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    executor === "unsafe"
                      ? "bg-white text-red-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Unsafe
                </button>
              </div>
            </div>

            <div>
              <div className="mb-1 text-xs font-medium text-slate-700">
                Concurrency model
              </div>
              <div
                className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs"
                role="group"
                aria-label="Concurrency model"
              >
                <button
                  type="button"
                  onClick={() => setModel("shared_memory")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    model === "shared_memory"
                      ? "bg-white text-brand-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Shared memory
                </button>
                <button
                  type="button"
                  onClick={() => setModel("message_passing")}
                  className={`rounded px-3 py-1 font-medium transition-colors ${
                    model === "message_passing"
                      ? "bg-white text-brand-700 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Message passing
                </button>
              </div>
            </div>

            <label className="block text-xs font-medium text-slate-700">
              Seed
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 block w-24 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs tabular-nums"
              />
            </label>
          </div>

          <div className="flex items-center gap-2">
            {history.length > 0 ? (
              <button
                type="button"
                onClick={() => setHistory([])}
                className="rounded border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear history
              </button>
            ) : null}
            <button
              type="button"
              onClick={handleRun}
              disabled={raceMutation.isPending}
              className="rounded bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {raceMutation.isPending ? "Running…" : "Run experiment"}
            </button>
          </div>
        </div>

        {executor === "unsafe" ? (
          <div className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
            The unsafe executor runs only on a fresh temporary SQLite database
            without the partial unique index. Your main database is never
            touched.
          </div>
        ) : null}

        {errorMessage ? (
          <div
            role="alert"
            className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
          >
            {errorMessage}
          </div>
        ) : null}
      </section>

      {latest ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Double assignments
            </div>
            <div
              data-testid="double-assignment-count"
              className={`mt-2 tabular-nums text-4xl font-bold ${
                latest.double_assignments > 0
                  ? "text-red-700"
                  : "text-emerald-700"
              }`}
            >
              {latest.double_assignments}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              DB cross-check: {latest.db_double_assignments}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Shortfalls
            </div>
            <div className="mt-2 tabular-nums text-3xl font-semibold text-amber-700">
              {latest.shortfalls}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              Under-filled requests
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Elapsed
            </div>
            <div className="mt-2 tabular-nums text-3xl font-semibold text-slate-900">
              {latest.elapsed_ms.toFixed(0)} ms
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {latest.threads} threads · {latest.incidents} calls
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Configuration
            </div>
            <div className="mt-2 text-sm font-semibold capitalize text-slate-900">
              {latest.executor} executor
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {latest.model.replace("_", " ")} · fleet {latest.fleet_size}
            </div>
          </div>
        </div>
      ) : null}

      {history.length > 0 ? (
        <section className="space-y-3 rounded-md border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">
            Run history ({history.length})
          </h2>
          <RaceChart history={history} />
        </section>
      ) : null}

      {latest && latest.conflicts.length > 0 ? (
        <section className="overflow-hidden rounded-md border border-red-200 bg-white">
          <div className="border-b border-red-100 bg-red-50 px-5 py-3">
            <h2 className="text-sm font-semibold text-red-900">
              Conflicts ({latest.conflicts.length})
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table
              className="w-full text-left text-sm"
              data-testid="conflicts-table"
            >
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <tr>
                  <th className="px-4 py-2">Unit</th>
                  <th className="px-4 py-2">First claimant</th>
                  <th className="px-4 py-2">Conflicting claimant</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {latest.conflicts.map((c, idx) => (
                  <tr key={idx}>
                    <td className="tabular-nums font-mono px-4 py-2 font-medium text-red-800">
                      {c.unit}
                    </td>
                    <td className="tabular-nums font-mono px-4 py-2 text-slate-700">
                      {c.incident_a}
                    </td>
                    <td className="tabular-nums font-mono px-4 py-2 text-red-700">
                      {c.incident_b}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </div>
  );
}
