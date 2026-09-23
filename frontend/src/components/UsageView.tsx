import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { CalibrationResult, UsageSummary, UtilityBill } from "../types";

interface Props {
  onFlash: (msg: string) => void;
  onGoToSettings: () => void;
}

const RANGES = [
  { label: "7d", days: 7 },
  { label: "30d", days: 30 },
  { label: "90d", days: 90 },
];

function todayStr(): string {
  return new Date().toISOString().slice(0, 10);
}

function daysAgoStr(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

/** Reconstruct the full local date range so empty days show as zero-height
 * bars instead of just vanishing from the chart. */
function buildDayBuckets(summary: UsageSummary, days: number): { day: string; gallons: number }[] {
  const byDay = new Map(summary.by_day.map((d) => [d.day, d.gallons]));
  const out: { day: string; gallons: number }[] = [];
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    const key = d.toISOString().slice(0, 10);
    out.push({ day: key, gallons: byDay.get(key) ?? 0 });
  }
  return out;
}

function formatDayLabel(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function UsageView({ onFlash, onGoToSettings }: Props) {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [days, setDays] = useState(30);
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [bills, setBills] = useState<UtilityBill[]>([]);
  const [creatingBill, setCreatingBill] = useState(false);
  const [billStart, setBillStart] = useState(daysAgoStr(30));
  const [billEnd, setBillEnd] = useState(todayStr());
  const [billGallons, setBillGallons] = useState("");
  const [billCost, setBillCost] = useState("");
  const [savingBill, setSavingBill] = useState(false);
  const [calibratingId, setCalibratingId] = useState<number | null>(null);
  const [calibrationResult, setCalibrationResult] = useState<CalibrationResult | null>(null);

  const load = useCallback(async () => {
    try {
      setSummary(await api.getUsageSummary(days));
    } catch (e) {
      onFlash((e as Error).message);
    }
  }, [days, onFlash]);

  const loadBills = useCallback(async () => {
    try {
      setBills(await api.getBills());
    } catch (e) {
      onFlash((e as Error).message);
    }
  }, [onFlash]);

  useEffect(() => {
    api.getSettings().then((s) => setEnabled(s.usage_tracking_enabled));
  }, []);

  useEffect(() => {
    if (enabled) load();
  }, [enabled, load]);

  useEffect(() => {
    if (enabled) loadBills();
  }, [enabled, loadBills]);

  async function saveBill() {
    const gal = Number(billGallons);
    if (!gal || gal <= 0) return onFlash("Enter the bill's total gallons");
    setSavingBill(true);
    try {
      await api.createBill({
        period_start: billStart,
        period_end: billEnd,
        gallons: gal,
        cost: billCost ? Number(billCost) : null,
        notes: "",
      });
      setCreatingBill(false);
      setBillGallons("");
      setBillCost("");
      await loadBills();
      onFlash("Bill added");
    } catch (e) {
      onFlash((e as Error).message);
    } finally {
      setSavingBill(false);
    }
  }

  async function removeBill(id: number) {
    if (!window.confirm("Delete this bill?")) return;
    try {
      await api.deleteBill(id);
      await loadBills();
    } catch (e) {
      onFlash((e as Error).message);
    }
  }

  async function calibrate(bill: UtilityBill) {
    if (
      !window.confirm(
        `Apply a correction factor to all zones based on this bill?\n\n` +
          `This changes every zone's calibration equally — it's the only sound ` +
          `option with a single whole-house meter.`,
      )
    ) {
      return;
    }
    setCalibratingId(bill.id);
    setCalibrationResult(null);
    try {
      const result = await api.calibrateBill(bill.id);
      setCalibrationResult(result);
      onFlash(`Applied ${result.factor}× to ${result.zones_updated} zones`);
      await load();
    } catch (e) {
      onFlash((e as Error).message);
    } finally {
      setCalibratingId(null);
    }
  }

  if (enabled === false) {
    return (
      <section className="animate-rise">
        <h2 className="font-display text-2xl text-white">Water usage</h2>
        <div className="glass mt-4 rounded-xl2 p-10 text-center">
          <p className="text-4xl">📊</p>
          <p className="mt-3 text-moss-100/80">Usage tracking is turned off.</p>
          <p className="mt-1 text-sm text-moss-100/55">
            Turn it on in Settings to see gallons per zone and calibrate against a real bill.
          </p>
          <button
            onClick={onGoToSettings}
            className="mt-4 rounded-full bg-moss-500/20 px-4 py-2 text-sm font-medium text-moss-300 hover:bg-moss-500/30"
          >
            Go to Settings
          </button>
        </div>
      </section>
    );
  }

  const buckets = summary ? buildDayBuckets(summary, days) : [];
  const maxDay = Math.max(1, ...buckets.map((b) => b.gallons));
  const maxZone = Math.max(1, ...(summary?.by_zone.map((z) => z.gallons) ?? [1]));

  return (
    <section className="animate-rise">
      <div className="flex items-center justify-between">
        <h2 className="font-display text-2xl text-white">Water usage</h2>
        <div className="flex gap-1.5">
          {RANGES.map((r) => (
            <button
              key={r.days}
              onClick={() => setDays(r.days)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                days === r.days
                  ? "bg-moss-500 text-white"
                  : "bg-black/25 text-moss-100/70 hover:bg-black/40"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {/* Total + daily trend */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <p className="text-xs uppercase tracking-widest text-water-300">Last {days} days</p>
        <p className="mt-1 font-display text-4xl text-white">
          {summary ? summary.total_gallons.toLocaleString() : "…"}
          <span className="ml-2 text-lg text-moss-100/50">gallons (est.)</span>
        </p>

        {buckets.length > 0 && (
          <div className="mt-6 flex h-24 items-end gap-[3px]">
            {buckets.map((b) => (
              <div
                key={b.day}
                className="group relative flex-1"
                title={`${formatDayLabel(b.day)}: ${b.gallons.toFixed(1)} gal`}
              >
                <div
                  className="w-full rounded-t bg-gradient-to-t from-moss-600 to-water-400"
                  style={{ height: `${Math.max(2, (b.gallons / maxDay) * 96)}px` }}
                />
              </div>
            ))}
          </div>
        )}
        {buckets.length > 0 && (
          <div className="mt-1 flex justify-between text-[10px] text-moss-100/40">
            <span>{formatDayLabel(buckets[0].day)}</span>
            <span>{formatDayLabel(buckets[buckets.length - 1].day)}</span>
          </div>
        )}
      </div>

      {/* Per-zone breakdown */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <h3 className="font-display text-lg text-white">By zone</h3>
        {summary && summary.by_zone.length === 0 ? (
          <p className="mt-2 text-sm text-moss-100/50">No runs logged in this period yet.</p>
        ) : (
          <div className="mt-3 space-y-2.5">
            {summary?.by_zone.map((z) => (
              <div key={z.zone_number}>
                <div className="flex items-baseline justify-between text-sm">
                  <span className="text-moss-100/80">{z.zone_name}</span>
                  <span className="text-moss-100/50">
                    {z.gallons.toLocaleString()} gal · {z.run_count} run{z.run_count === 1 ? "" : "s"}
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-black/25">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-moss-500 to-water-400"
                    style={{ width: `${Math.max(2, (z.gallons / maxZone) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Utility bill calibration */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-display text-lg text-white">Calibrate against a bill</h3>
            <p className="mt-1 text-sm text-moss-100/60">
              Enter a real water bill's total and period; we'll fit one correction
              factor from your logged runs and apply it to every zone.
            </p>
          </div>
          {!creatingBill && (
            <button
              onClick={() => setCreatingBill(true)}
              className="shrink-0 rounded-full bg-moss-500/20 px-3 py-1.5 text-xs font-medium text-moss-300 hover:bg-moss-500/30"
            >
              + Add bill
            </button>
          )}
        </div>

        {creatingBill && (
          <div className="mt-4 rounded-xl bg-black/20 p-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-moss-100/60">Period start</label>
                <input
                  type="date"
                  value={billStart}
                  onChange={(e) => setBillStart(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-white/10 bg-black/25 px-2 py-1.5 text-sm text-white outline-none [color-scheme:dark]"
                />
              </div>
              <div>
                <label className="block text-xs text-moss-100/60">Period end</label>
                <input
                  type="date"
                  value={billEnd}
                  onChange={(e) => setBillEnd(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-white/10 bg-black/25 px-2 py-1.5 text-sm text-white outline-none [color-scheme:dark]"
                />
              </div>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-moss-100/60">Total gallons</label>
                <input
                  value={billGallons}
                  onChange={(e) => setBillGallons(e.target.value)}
                  inputMode="decimal"
                  placeholder="e.g. 2400"
                  className="mt-1 w-full rounded-lg border border-white/10 bg-black/25 px-2 py-1.5 text-sm text-white outline-none"
                />
              </div>
              <div>
                <label className="block text-xs text-moss-100/60">Cost (optional)</label>
                <input
                  value={billCost}
                  onChange={(e) => setBillCost(e.target.value)}
                  inputMode="decimal"
                  placeholder="e.g. 68.40"
                  className="mt-1 w-full rounded-lg border border-white/10 bg-black/25 px-2 py-1.5 text-sm text-white outline-none"
                />
              </div>
            </div>
            <div className="mt-3 flex gap-2">
              <button
                onClick={saveBill}
                disabled={savingBill}
                className="rounded-full bg-gradient-to-r from-moss-500 to-water-500 px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
              >
                {savingBill ? "Saving…" : "Save bill"}
              </button>
              <button
                onClick={() => setCreatingBill(false)}
                className="rounded-full bg-black/25 px-4 py-1.5 text-sm text-moss-100/70 hover:bg-black/40"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {calibrationResult && (
          <div className="mt-4 rounded-xl border border-moss-400/40 bg-moss-500/15 px-4 py-3 text-sm text-moss-100">
            ✅ Metered {calibrationResult.metered_gallons} gal vs. estimated{" "}
            {calibrationResult.estimated_gallons} gal → factor{" "}
            <b>{calibrationResult.factor}×</b> applied to {calibrationResult.zones_updated}{" "}
            zones.
          </div>
        )}

        {bills.length === 0 ? (
          <p className="mt-4 text-sm text-moss-100/50">No bills added yet.</p>
        ) : (
          <div className="mt-4 space-y-2">
            {bills.map((b) => (
              <div
                key={b.id}
                className="flex items-center justify-between gap-3 rounded-xl bg-black/20 px-4 py-3"
              >
                <div>
                  <p className="text-sm text-white">
                    {b.period_start} → {b.period_end}
                  </p>
                  <p className="text-xs text-moss-100/50">
                    metered {b.gallons.toLocaleString()} gal
                    {b.estimated_gallons != null &&
                      ` · estimated ${b.estimated_gallons.toLocaleString()} gal`}
                    {b.cost != null && ` · $${b.cost.toFixed(2)}`}
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button
                    onClick={() => calibrate(b)}
                    disabled={calibratingId === b.id}
                    className="rounded-full bg-water-500/20 px-3 py-1.5 text-xs font-medium text-water-300 hover:bg-water-500/30 disabled:opacity-50"
                  >
                    {calibratingId === b.id ? "Calibrating…" : "Calibrate"}
                  </button>
                  <button
                    onClick={() => removeBill(b.id)}
                    className="rounded-full p-1.5 text-clay-400 hover:bg-white/10"
                    aria-label="Delete bill"
                  >
                    🗑
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
