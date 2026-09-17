import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import type { DripSegmentInput, Zone, ZoneType, ZoneUpdate } from "../types";
import { ZONE_META, ZONE_TYPE_ORDER } from "../zoneMeta";

interface Props {
  zone: Zone;
  onClose: () => void;
  onSave: (update: ZoneUpdate) => Promise<void>;
}

function numOrNull(v: string): number | null {
  if (v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function ZoneConfigModal({ zone, onClose, onSave }: Props) {
  const [name, setName] = useState(zone.name);
  const [zoneType, setZoneType] = useState<ZoneType>(zone.zone_type);
  const [enabled, setEnabled] = useState(zone.enabled);
  const [headCount, setHeadCount] = useState(zone.head_count?.toString() ?? "");
  const [perHead, setPerHead] = useState(zone.per_head_gpm?.toString() ?? "");
  const [totalGph, setTotalGph] = useState(zone.zone_total_gph?.toString() ?? "");
  const [override, setOverride] = useState(zone.flow_gpm_override?.toString() ?? "");
  const [saving, setSaving] = useState(false);

  const isDrip = zoneType === "drip";

  // Per-tree/line drip builder: sums to zone_total_gph server-side. Loaded
  // once for zones that already are drip; a zone switched INTO drip starts
  // with an empty builder (there's nothing to load).
  const [segments, setSegments] = useState<DripSegmentInput[]>([]);
  useEffect(() => {
    if (zone.zone_type !== "drip") return;
    let cancelled = false;
    api
      .getDripSegments(zone.number)
      .then((res) => {
        if (!cancelled) {
          setSegments(
            res.segments.map((s) => ({
              label: s.label,
              emitter_gph: s.emitter_gph,
              emitter_count: s.emitter_count,
            })),
          );
        }
      })
      .catch(() => {
        /* fall back to manual total entry */
      });
    return () => {
      cancelled = true;
    };
  }, [zone.zone_type, zone.number]);

  const dripTotalGph = segments.reduce((sum, s) => sum + s.emitter_gph * s.emitter_count, 0);

  // Collapsed by default — a full tree-by-tree breakdown is a lot to look at
  // every time you just want to glance at or tweak a zone's flow.
  const [calculatorOpen, setCalculatorOpen] = useState(false);

  function addSegment() {
    setSegments((rows) => [...rows, { label: "", emitter_gph: 0.8, emitter_count: 4 }]);
  }
  function updateSegment(i: number, patch: Partial<DripSegmentInput>) {
    setSegments((rows) => rows.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));
  }
  function removeSegment(i: number) {
    setSegments((rows) => rows.filter((_, idx) => idx !== i));
  }
  function switchToSimple() {
    if (
      segments.length > 0 &&
      !window.confirm("Clear the per-tree breakdown and switch to a single number?")
    ) {
      return;
    }
    if (dripTotalGph > 0) setTotalGph(dripTotalGph.toFixed(1));
    setSegments([]);
    setCalculatorOpen(false);
  }

  async function save() {
    setSaving(true);
    try {
      if (isDrip) {
        // Persists and recomputes zone_total_gph server-side when non-empty.
        await api.saveDripSegments(zone.number, segments);
      }
      await onSave({
        name,
        zone_type: zoneType,
        enabled,
        head_count: numOrNull(headCount),
        per_head_gpm: numOrNull(perHead),
        // Segments own the total once any exist — don't clobber it with a
        // possibly-stale manual value.
        zone_total_gph: isDrip && segments.length > 0 ? undefined : numOrNull(totalGph),
        flow_gpm_override: numOrNull(override),
      });
      onClose();
    } finally {
      setSaving(false);
    }
  }

  // Portal straight to <body> so this overlay is always fixed to the real
  // viewport, regardless of any ancestor's transform (see ScheduleEditorModal).
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex flex-col overflow-y-auto bg-black/50 p-4 backdrop-blur-sm animate-rise sm:p-8"
      onClick={onClose}
    >
      {/* margin:auto centers when it fits and, unlike grid place-items-center,
          collapses to 0 (top-aligned + scrollable) instead of clipping when
          the content is taller than the viewport. */}
      <div
        className="glass m-auto w-full max-w-md rounded-xl2 p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="font-display text-xl text-white">
            Zone {zone.number}
          </h2>
          <button onClick={onClose} className="rounded-full p-2 text-moss-100/60 hover:bg-white/10">
            ✕
          </button>
        </div>

        <label className="mt-4 block text-xs text-moss-100/60">Name</label>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
        />

        <label className="mt-4 block text-xs text-moss-100/60">Type</label>
        <div className="mt-1 grid grid-cols-3 gap-1.5">
          {ZONE_TYPE_ORDER.filter((t) => t !== "unknown").map((t) => (
            <button
              key={t}
              onClick={() => setZoneType(t)}
              className={`rounded-lg px-2 py-2 text-xs transition ${
                zoneType === t ? "bg-moss-500 text-white" : "bg-black/25 text-moss-100/70 hover:bg-black/40"
              }`}
            >
              <span className="mr-1">{ZONE_META[t].glyph}</span>
              {ZONE_META[t].label.split(" ")[0]}
            </button>
          ))}
        </div>

        {isDrip ? (
          <div className="mt-4">
            <div className="flex items-center justify-between">
              <label className="text-xs text-moss-100/60">Flow rate</label>
              {!calculatorOpen && (
                <button
                  onClick={() => setCalculatorOpen(true)}
                  className="flex items-center gap-1 rounded-full bg-water-500/15 px-2.5 py-1 text-xs text-water-300 transition hover:bg-water-500/25"
                >
                  🧮 {segments.length > 0 ? `Edit ${segments.length} lines` : "Build from trees"}
                </button>
              )}
            </div>

            {!calculatorOpen ? (
              // Simple mode: one number, or a read-only rollup of the saved
              // per-tree breakdown. Either way, no clutter by default.
              <>
                {segments.length > 0 ? (
                  <div className="mt-1 flex items-center justify-between rounded-xl bg-black/20 px-3 py-2.5">
                    <span className="text-sm text-moss-100/60">
                      {segments.length} tree{segments.length === 1 ? "" : "s"}/lines
                    </span>
                    <span className="font-display text-lg text-water-300">
                      {dripTotalGph.toFixed(1)} GPH
                    </span>
                  </div>
                ) : (
                  <input
                    value={totalGph}
                    onChange={(e) => setTotalGph(e.target.value)}
                    inputMode="decimal"
                    placeholder="e.g. 60"
                    className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
                  />
                )}
                <p className="mt-1 text-xs text-moss-100/50">
                  {segments.length > 0
                    ? "Tap the calculator to add, edit, or remove a tree."
                    : "Total zone flow in gallons/hour, or tap the calculator to build it tree-by-tree."}
                </p>
              </>
            ) : (
              // Calculator mode: one row per tree/line, capped height so 15
              // rows don't take over the whole modal.
              <div className="mt-2">
                <div className="flex items-center justify-between">
                  <span className="font-display text-lg text-water-300">
                    {dripTotalGph.toFixed(1)} GPH
                  </span>
                  <button
                    onClick={() => setCalculatorOpen(false)}
                    className="rounded-full bg-black/25 px-3 py-1 text-xs text-moss-100/70 hover:bg-black/40"
                  >
                    Done ✓
                  </button>
                </div>

                <div className="mt-2 max-h-64 space-y-2 overflow-y-auto pr-1">
                  {segments.map((seg, i) => (
                    <div key={i} className="rounded-xl bg-black/20 p-2.5">
                      <div className="flex items-center gap-2">
                        <input
                          value={seg.label}
                          onChange={(e) => updateSegment(i, { label: e.target.value })}
                          placeholder="e.g. Peach tree #1"
                          className="min-w-0 flex-1 rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-sm text-white outline-none"
                        />
                        <button
                          onClick={() => removeSegment(i)}
                          className="rounded-full p-1.5 text-clay-400 hover:bg-white/10"
                          aria-label="Remove line"
                        >
                          ✕
                        </button>
                      </div>
                      <div className="mt-2 flex items-center gap-1.5 text-xs text-moss-100/60">
                        <input
                          type="number"
                          step={0.1}
                          min={0.1}
                          value={seg.emitter_gph}
                          onChange={(e) => updateSegment(i, { emitter_gph: Number(e.target.value) })}
                          className="w-16 rounded-lg border border-white/10 bg-black/30 px-2 py-1 text-center text-sm text-white outline-none"
                        />
                        <span>GPH ×</span>
                        <input
                          type="number"
                          min={1}
                          value={seg.emitter_count}
                          onChange={(e) =>
                            updateSegment(i, { emitter_count: Number(e.target.value) })
                          }
                          className="w-14 rounded-lg border border-white/10 bg-black/30 px-2 py-1 text-center text-sm text-white outline-none"
                        />
                        <span>
                          emitters = {(seg.emitter_gph * seg.emitter_count).toFixed(1)} GPH
                        </span>
                      </div>
                    </div>
                  ))}
                </div>

                <button
                  onClick={addSegment}
                  className="mt-2 w-full rounded-xl border border-dashed border-white/15 py-2 text-sm text-moss-100/60 transition hover:border-moss-400 hover:text-moss-100"
                >
                  + Add tree / line
                </button>

                {segments.length > 0 && (
                  <button
                    onClick={switchToSimple}
                    className="mt-2 w-full text-center text-xs text-moss-100/40 hover:text-clay-400"
                  >
                    Switch to a single number instead
                  </button>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-moss-100/60"># of heads</label>
              <input
                value={headCount}
                onChange={(e) => setHeadCount(e.target.value)}
                inputMode="numeric"
                className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
              />
            </div>
            <div>
              <label className="block text-xs text-moss-100/60">GPM / head</label>
              <input
                value={perHead}
                onChange={(e) => setPerHead(e.target.value)}
                inputMode="decimal"
                className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
              />
            </div>
          </div>
        )}

        <label className="mt-4 block text-xs text-moss-100/60">
          Flow override (GPM) — optional, wins over the estimate
        </label>
        <input
          value={override}
          onChange={(e) => setOverride(e.target.value)}
          inputMode="decimal"
          placeholder="leave blank to estimate"
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
        />

        <label className="mt-4 flex items-center justify-between rounded-xl bg-black/20 px-3 py-2.5">
          <span className="text-sm text-moss-100/80">Zone enabled</span>
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
            className="h-5 w-5 accent-moss-500"
          />
        </label>

        <button
          onClick={save}
          disabled={saving}
          className="mt-5 w-full rounded-xl bg-gradient-to-r from-moss-500 to-water-500 py-3 font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95 disabled:opacity-50"
        >
          {saving ? "Saving…" : "Save zone"}
        </button>
      </div>
    </div>,
    document.body,
  );
}
