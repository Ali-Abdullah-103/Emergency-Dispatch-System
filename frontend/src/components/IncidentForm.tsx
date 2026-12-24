import type { Place } from "../api/client";
import { missingDraftFields, type IncidentDraft } from "./incidentDraft";

const TYPES = ["fire", "medical", "accident", "crime", "chemical", "other"];
const BUILDINGS = ["residential", "commercial", "industrial"];
const CONDITIONS = ["cardiac", "trauma", "breathing", "burns", "other"];
const SEVERITIES = ["low", "medium", "high"];

interface IncidentFormProps {
  draft: IncidentDraft;
  places: Place[];
  onChange: (next: IncidentDraft) => void;
  onDispatch: () => void;
  dispatching: boolean;
  errorMessage: string | null;
}

export function IncidentForm({
  draft,
  places,
  onChange,
  onDispatch,
  dispatching,
  errorMessage,
}: IncidentFormProps) {
  const missingSet = new Set(missingDraftFields(draft));
  const typeMissing = missingSet.has("type");
  const locMissing = missingSet.has("location");
  const canDispatch =
    !dispatching &&
    !typeMissing &&
    !locMissing &&
    draft.description.trim().length > 0;

  const set = <K extends keyof IncidentDraft>(
    key: K,
    value: IncidentDraft[K],
  ) => onChange({ ...draft, [key]: value });

  const handlePlaceSelect = (name: string) => {
    const found = places.find((p) => p.name === name);
    if (found) {
      onChange({
        ...draft,
        location_name: found.name,
        lat: String(found.lat),
        lon: String(found.lon),
      });
    } else {
      set("location_name", name);
    }
  };

  const baseInput =
    "mt-1 w-full rounded-lg border px-3 py-2 text-sm transition-colors focus:outline-none focus:ring-3 focus:ring-brand-600/15";
  const okInput = `${baseInput} border-slate-300 bg-white focus:border-brand-600`;
  const errInput = `${baseInput} border-red-400 bg-red-50/70 text-red-900 focus:border-red-500`;

  return (
    <section
      className="overflow-hidden rounded-xl border border-slate-200/90 bg-white shadow-sm"
      aria-label="Structured incident"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/70 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Incident card
          </h2>
          <p className="text-xs text-slate-500">
            Review or edit extracted fields before dispatching.
          </p>
        </div>
        {missingSet.size > 0 ? (
          <span className="rounded-full border border-red-200 bg-red-50 px-3 py-1 text-xs font-medium text-red-700">
            Missing: {[...missingSet].join(", ")}
          </span>
        ) : (
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
            Ready to dispatch
          </span>
        )}
      </div>

      <div className="p-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <label className="block text-xs font-medium text-slate-700">
            Type {typeMissing ? <span className="text-red-600">*</span> : null}
            <select
              aria-label="Incident type"
              value={draft.type}
              onChange={(e) => set("type", e.target.value)}
              className={typeMissing ? errInput : okInput}
            >
              <option value="">Select type…</option>
              {TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Location{" "}
            {locMissing ? <span className="text-red-600">*</span> : null}
            <select
              aria-label="Known location"
              value={
                places.some((p) => p.name === draft.location_name)
                  ? draft.location_name
                  : ""
              }
              onChange={(e) => handlePlaceSelect(e.target.value)}
              className={locMissing ? errInput : okInput}
            >
              <option value="">
                {draft.location_name
                  ? `${draft.location_name} (pick to change)`
                  : "Select place or sector…"}
              </option>
              {places.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Location label
            <input
              type="text"
              value={draft.location_name}
              onChange={(e) => set("location_name", e.target.value)}
              placeholder="e.g. Blue Area"
              className={locMissing ? errInput : okInput}
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Latitude
            <input
              type="text"
              inputMode="decimal"
              value={draft.lat}
              onChange={(e) => set("lat", e.target.value)}
              placeholder="33.7100"
              className={`tabular-nums font-mono ${locMissing ? errInput : okInput}`}
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Longitude
            <input
              type="text"
              inputMode="decimal"
              value={draft.lon}
              onChange={(e) => set("lon", e.target.value)}
              placeholder="73.0550"
              className={`tabular-nums font-mono ${locMissing ? errInput : okInput}`}
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Injured
            <input
              type="number"
              min={0}
              value={draft.injured}
              onChange={(e) => set("injured", e.target.value)}
              className={`tabular-nums ${okInput}`}
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Floors
            <input
              type="number"
              min={1}
              value={draft.floors}
              onChange={(e) => set("floors", e.target.value)}
              placeholder="Not reported"
              className={`tabular-nums ${okInput}`}
            />
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Building
            <select
              value={draft.building}
              onChange={(e) => set("building", e.target.value)}
              className={okInput}
            >
              <option value="">Not reported</option>
              {BUILDINGS.map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Condition
            <select
              value={draft.condition}
              onChange={(e) => set("condition", e.target.value)}
              className={okInput}
            >
              <option value="">Not reported</option>
              {CONDITIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-medium text-slate-700">
            Severity
            <select
              value={draft.severity}
              onChange={(e) => set("severity", e.target.value)}
              className={okInput}
            >
              <option value="">Not reported</option>
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>

          <div className="flex flex-wrap items-end gap-3 pb-1 md:col-span-2">
            {(["trapped", "armed", "hazmat"] as const).map((flag) => (
              <label
                key={flag}
                className={`inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-sm transition-colors ${
                  draft[flag]
                    ? "border-red-300 bg-red-50 text-red-900"
                    : "border-slate-200 bg-slate-50/70 text-slate-700 hover:bg-slate-100"
                }`}
              >
                <input
                  type="checkbox"
                  checked={draft[flag]}
                  onChange={(e) => set(flag, e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 accent-red-600"
                />
                <span className="capitalize">{flag}</span>
              </label>
            ))}
          </div>
        </div>

        {errorMessage ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700"
          >
            {errorMessage}
          </div>
        ) : null}

        <div className="mt-5 flex justify-end border-t border-slate-100 pt-4">
          <button
            type="button"
            onClick={onDispatch}
            disabled={!canDispatch}
            className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-medium text-white shadow-xs transition-all hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none"
          >
            {dispatching ? "Dispatching…" : "Dispatch units"}
          </button>
        </div>
      </div>
    </section>
  );
}
