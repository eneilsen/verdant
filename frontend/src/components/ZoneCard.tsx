import { useState } from "react";
import type { Zone } from "../types";
import { ZONE_META, fmtCountdown } from "../zoneMeta";

interface Props {
  zone: Zone;
  isActive: boolean;
  remaining: number;
  disabled: boolean;
  onStart: (minutes: number) => void;
  onStop: () => void;
  onConfig: () => void;
}

const QUICK = [5, 10, 15];

export function ZoneCard({ zone, isActive, remaining, disabled, onStart, onStop, onConfig }: Props) {
  const meta = ZONE_META[zone.zone_type];
  const [minutes, setMinutes] = useState(10);

  return (
    <div
      className={`glass group relative overflow-hidden rounded-3xl p-5 transition duration-300 ${
        isActive ? "ring-2" : "hover:-translate-y-0.5"
      } ${!zone.enabled ? "opacity-55" : ""}`}
      style={isActive ? { boxShadow: `0 0 0 1px ${meta.accent}, 0 12px 40px -12px ${meta.accent}` } : undefined}
    >
      {isActive && (
        <div className="watering-wave absolute inset-x-0 top-0 h-1" />
      )}

      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div
            className="grid h-11 w-11 place-items-center rounded-2xl text-xl"
            style={{ background: `color-mix(in srgb, ${meta.accent} 22%, transparent)` }}
          >
            {meta.glyph}
          </div>
          <div>
            <p className="font-medium text-white">{zone.name}</p>
            <p className="text-xs text-moss-100/60">
              #{zone.number} · {meta.label}
            </p>
          </div>
        </div>
        <button
          onClick={onConfig}
          aria-label="Configure zone"
          className="rounded-full p-2 text-moss-100/50 transition hover:bg-white/10 hover:text-white"
        >
          ⚙
        </button>
      </div>

      <div className="mt-4 flex items-center gap-2 text-xs text-moss-100/60">
        <span className="rounded-full bg-black/25 px-2.5 py-1">
          {zone.zone_type === "drip"
            ? `~${(zone.resolved_flow_gpm * 60).toFixed(1)} GPH`
            : `~${zone.resolved_flow_gpm} GPM`}
        </span>
        {zone.calibration_factor !== 1 && (
          <span className="rounded-full bg-water-500/20 px-2.5 py-1 text-water-300">
            calibrated
          </span>
        )}
      </div>

      {isActive ? (
        <div className="mt-5 flex items-center justify-between">
          <span className="font-display text-2xl tabular-nums text-water-300">
            {fmtCountdown(remaining)}
          </span>
          <button
            onClick={onStop}
            disabled={disabled}
            className="rounded-full bg-clay-400 px-4 py-2 text-sm font-semibold text-moss-900 transition hover:brightness-110 active:scale-95 disabled:opacity-50"
          >
            Stop
          </button>
        </div>
      ) : (
        <div className="mt-5">
          <div className="flex items-center gap-1.5">
            {QUICK.map((m) => (
              <button
                key={m}
                onClick={() => setMinutes(m)}
                className={`flex-1 rounded-lg py-1.5 text-xs font-medium transition ${
                  minutes === m
                    ? "bg-moss-500 text-white"
                    : "bg-black/25 text-moss-100/70 hover:bg-black/40"
                }`}
              >
                {m}m
              </button>
            ))}
          </div>
          <button
            onClick={() => onStart(minutes)}
            disabled={disabled || !zone.enabled}
            className="mt-2.5 w-full rounded-xl bg-gradient-to-r from-moss-500 to-water-500 py-2.5 text-sm font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95 disabled:cursor-not-allowed disabled:opacity-50"
          >
            ▶ Run {minutes} min
          </button>
        </div>
      )}
    </div>
  );
}
