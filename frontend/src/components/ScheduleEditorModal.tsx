import { useState } from "react";
import { createPortal } from "react-dom";
import type { Schedule, ScheduleFrequency, ScheduleInput, ScheduleZoneIn, Zone } from "../types";
import { Toggle } from "./Toggle";

interface Props {
  zones: Zone[];
  schedule: Schedule | null; // null = creating new
  onClose: () => void;
  onSave: (input: ScheduleInput) => Promise<void>;
}

const DAY_LABELS: { key: string; label: string }[] = [
  { key: "mon", label: "M" },
  { key: "tue", label: "T" },
  { key: "wed", label: "W" },
  { key: "thu", label: "T" },
  { key: "fri", label: "F" },
  { key: "sat", label: "S" },
  { key: "sun", label: "S" },
];

const FREQ_OPTIONS: { key: ScheduleFrequency; label: string }[] = [
  { key: "days_of_week", label: "Days of week" },
  { key: "interval", label: "Every N days" },
  { key: "odd", label: "Odd days" },
  { key: "even", label: "Even days" },
];

function todayStr(): string {
  return new Date().toISOString().slice(0, 10);
}

export function ScheduleEditorModal({ zones, schedule, onClose, onSave }: Props) {
  const editing = schedule !== null;
  const [name, setName] = useState(schedule?.name ?? "");
  const [enabled, setEnabled] = useState(schedule?.enabled ?? true);
  const [startTime, setStartTime] = useState(schedule?.start_time ?? "06:00");
  const [frequency, setFrequency] = useState<ScheduleFrequency>(
    schedule?.frequency ?? "days_of_week",
  );
  const [days, setDays] = useState<string[]>(schedule?.days ?? []);
  const [intervalDays, setIntervalDays] = useState(schedule?.interval_days ?? 3);
  const [anchorDate, setAnchorDate] = useState(schedule?.anchor_date ?? todayStr());
  const [seasonalPct, setSeasonalPct] = useState(schedule?.seasonal_adjust_pct ?? 100);
  const [skipRain, setSkipRain] = useState(schedule?.skip_if_rain ?? true);
  const [zoneRows, setZoneRows] = useState<ScheduleZoneIn[]>(
    schedule?.zones.map((z) => ({ zone_number: z.zone_number, duration_minutes: z.duration_minutes })) ?? [],
  );
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function toggleDay(key: string) {
    setDays((d) => (d.includes(key) ? d.filter((x) => x !== key) : [...d, key]));
  }

  function addZoneRow() {
    const used = new Set(zoneRows.map((r) => r.zone_number));
    const next = zones.find((z) => !used.has(z.number));
    if (!next) return;
    setZoneRows((rows) => [...rows, { zone_number: next.number, duration_minutes: 10 }]);
  }

  function updateRow(i: number, patch: Partial<ScheduleZoneIn>) {
    setZoneRows((rows) => rows.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));
  }

  function removeRow(i: number) {
    setZoneRows((rows) => rows.filter((_, idx) => idx !== i));
  }

  function moveRow(i: number, dir: -1 | 1) {
    setZoneRows((rows) => {
      const j = i + dir;
      if (j < 0 || j >= rows.length) return rows;
      const copy = [...rows];
      [copy[i], copy[j]] = [copy[j], copy[i]];
      return copy;
    });
  }

  function zoneName(number: number): string {
    return zones.find((z) => z.number === number)?.name ?? `Zone ${number}`;
  }

  function optionsForRow(currentZoneNumber: number): Zone[] {
    const usedElsewhere = new Set(
      zoneRows.filter((r) => r.zone_number !== currentZoneNumber).map((r) => r.zone_number),
    );
    return zones.filter((z) => !usedElsewhere.has(z.number));
  }

  const totalMinutes = zoneRows.reduce((sum, r) => sum + r.duration_minutes, 0);

  async function save() {
    if (!name.trim()) return setError("Give the schedule a name.");
    if (zoneRows.length === 0) return setError("Add at least one zone.");
    if (frequency === "days_of_week" && days.length === 0) {
      return setError("Select at least one day of the week.");
    }
    if (frequency === "interval" && (!intervalDays || intervalDays < 1)) {
      return setError("Set a valid interval (days).");
    }
    setError(null);
    setSaving(true);
    try {
      await onSave({
        name: name.trim(),
        enabled,
        start_time: startTime,
        frequency,
        days: frequency === "days_of_week" ? days : [],
        interval_days: frequency === "interval" ? intervalDays : null,
        anchor_date: frequency === "interval" ? anchorDate : null,
        seasonal_adjust_pct: seasonalPct,
        skip_if_rain: skipRain,
        zones: zoneRows,
      });
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  // Portal straight to <body>: this overlay must be fixed to the real
  // viewport, and any ancestor with a non-"none" transform (e.g. a
  // .animate-rise section, once its entry animation finishes and holds via
  // fill-mode) would otherwise become its containing block, shrinking
  // "inset-0" down to that ancestor's own content box instead of the screen.
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex flex-col overflow-y-auto bg-black/50 p-4 backdrop-blur-sm animate-rise sm:p-8"
      onClick={onClose}
    >
      {/* margin:auto centers when it fits and, unlike grid place-items-center,
          collapses to 0 (top-aligned + scrollable) instead of clipping when
          the content is taller than the viewport. */}
      <div
        className="glass m-auto w-full max-w-lg rounded-xl2 p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="font-display text-xl text-white">
            {editing ? "Edit schedule" : "New schedule"}
          </h2>
          <button onClick={onClose} className="rounded-full p-2 text-moss-100/60 hover:bg-white/10">
            ✕
          </button>
        </div>

        <label className="mt-4 block text-xs text-moss-100/60">Name</label>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Front lawn — mornings"
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
        />

        <label className="mt-4 block text-xs text-moss-100/60">Start time</label>
        <input
          type="time"
          value={startTime}
          onChange={(e) => setStartTime(e.target.value)}
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400 [color-scheme:dark]"
        />

        <label className="mt-4 block text-xs text-moss-100/60">Frequency</label>
        <div className="mt-1 grid grid-cols-2 gap-1.5">
          {FREQ_OPTIONS.map((f) => (
            <button
              key={f.key}
              onClick={() => setFrequency(f.key)}
              className={`rounded-lg px-2 py-2 text-xs transition ${
                frequency === f.key
                  ? "bg-moss-500 text-white"
                  : "bg-black/25 text-moss-100/70 hover:bg-black/40"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        {frequency === "days_of_week" && (
          <div className="mt-3 flex gap-1.5">
            {DAY_LABELS.map(({ key, label }) => (
              <button
                key={key}
                onClick={() => toggleDay(key)}
                title={key}
                className={`flex-1 rounded-lg py-2 text-xs font-medium transition ${
                  days.includes(key)
                    ? "bg-moss-500 text-white"
                    : "bg-black/25 text-moss-100/60 hover:bg-black/40"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        )}

        {frequency === "interval" && (
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-moss-100/60">Every N days</label>
              <input
                type="number"
                min={1}
                max={60}
                value={intervalDays}
                onChange={(e) => setIntervalDays(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
              />
            </div>
            <div>
              <label className="block text-xs text-moss-100/60">Starting on</label>
              <input
                type="date"
                value={anchorDate}
                onChange={(e) => setAnchorDate(e.target.value)}
                className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400 [color-scheme:dark]"
              />
            </div>
          </div>
        )}

        <label className="mt-4 block text-xs text-moss-100/60">
          Seasonal adjust — {seasonalPct}%
        </label>
        <input
          type="range"
          min={10}
          max={200}
          step={5}
          value={seasonalPct}
          onChange={(e) => setSeasonalPct(Number(e.target.value))}
          className="mt-2 w-full accent-moss-500"
        />

        <div className="mt-4">
          <Toggle
            checked={skipRain}
            onChange={setSkipRain}
            label="Skip if raining"
            hint="Honor the rain sensor / rain delay when this fires."
          />
        </div>

        <div className="mt-4">
          <Toggle checked={enabled} onChange={setEnabled} label="Schedule enabled" />
        </div>

        {/* Zones */}
        <div className="mt-5">
          <div className="flex items-center justify-between">
            <label className="text-xs text-moss-100/60">Zones, in run order</label>
            <span className="text-xs text-moss-100/50">{totalMinutes} min total</span>
          </div>

          <div className="mt-2 space-y-2">
            {zoneRows.map((row, i) => (
              <div
                key={i}
                className="flex items-center gap-2 rounded-xl bg-black/20 px-2 py-2"
              >
                <select
                  value={row.zone_number}
                  onChange={(e) => updateRow(i, { zone_number: Number(e.target.value) })}
                  className="min-w-0 flex-1 rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-sm text-white outline-none"
                >
                  {optionsForRow(row.zone_number).map((z) => (
                    <option key={z.number} value={z.number} className="bg-moss-900">
                      #{z.number} {z.name}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  min={1}
                  max={360}
                  value={row.duration_minutes}
                  onChange={(e) => updateRow(i, { duration_minutes: Number(e.target.value) })}
                  className="w-16 rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-center text-sm text-white outline-none"
                />
                <span className="text-xs text-moss-100/50">min</span>
                <div className="flex flex-col">
                  <button
                    onClick={() => moveRow(i, -1)}
                    disabled={i === 0}
                    className="px-1 text-moss-300 disabled:opacity-30"
                  >
                    ▲
                  </button>
                  <button
                    onClick={() => moveRow(i, 1)}
                    disabled={i === zoneRows.length - 1}
                    className="px-1 text-moss-300 disabled:opacity-30"
                  >
                    ▼
                  </button>
                </div>
                <button
                  onClick={() => removeRow(i)}
                  className="rounded-full p-1.5 text-clay-400 hover:bg-white/10"
                  aria-label={`Remove ${zoneName(row.zone_number)}`}
                >
                  ✕
                </button>
              </div>
            ))}
          </div>

          <button
            onClick={addZoneRow}
            disabled={zoneRows.length >= zones.length}
            className="mt-2 w-full rounded-xl border border-dashed border-white/15 py-2 text-sm text-moss-100/60 transition hover:border-moss-400 hover:text-moss-100 disabled:opacity-40"
          >
            + Add zone
          </button>
        </div>

        {error && (
          <p className="mt-4 rounded-xl border border-clay-400/40 bg-clay-400/10 px-4 py-2 text-sm text-clay-400">
            {error}
          </p>
        )}

        <button
          onClick={save}
          disabled={saving}
          className="mt-5 w-full rounded-xl bg-gradient-to-r from-moss-500 to-water-500 py-3 font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95 disabled:opacity-50"
        >
          {saving ? "Saving…" : editing ? "Save changes" : "Create schedule"}
        </button>
      </div>
    </div>,
    document.body,
  );
}
