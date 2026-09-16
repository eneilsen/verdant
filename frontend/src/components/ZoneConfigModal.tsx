import { useState } from "react";
import { createPortal } from "react-dom";
import type { Zone, ZoneType, ZoneUpdate } from "../types";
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

  async function save() {
    setSaving(true);
    try {
      await onSave({
        name,
        zone_type: zoneType,
        enabled,
        head_count: numOrNull(headCount),
        per_head_gpm: numOrNull(perHead),
        zone_total_gph: numOrNull(totalGph),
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
            <label className="block text-xs text-moss-100/60">
              Total zone flow (gallons per hour)
            </label>
            <input
              value={totalGph}
              onChange={(e) => setTotalGph(e.target.value)}
              inputMode="decimal"
              placeholder="e.g. 60"
              className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
            />
            <p className="mt-1 text-xs text-moss-100/50">
              Drip is rated in GPH. Sum your emitters' flow, or measure at the meter.
            </p>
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
