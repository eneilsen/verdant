import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import type { BuiltinProgram, BuiltinSchedule } from "../types";
import { Spinner } from "./Spinner";

interface Props {
  onClose: () => void;
}

const DAY_LABEL: Record<string, string> = {
  mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun",
};

function humanizeFrequency(p: BuiltinProgram): string {
  if (p.frequency === "custom") {
    if (p.days_of_week.length === 7) return "Every day";
    if (p.days_of_week.length === 0) return "No days set";
    return p.days_of_week.map((d) => DAY_LABEL[d] ?? d).join(", ");
  }
  if (p.frequency === "cyclic") {
    return `Every ${p.interval_days} day${p.interval_days === 1 ? "" : "s"}`;
  }
  return p.frequency === "odd" ? "Odd calendar days" : "Even calendar days";
}

function formatStartTime(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export function BuiltinScheduleModal({ onClose }: Props) {
  const [schedule, setSchedule] = useState<BuiltinSchedule | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getBuiltinSchedule()
      .then((s) => {
        if (!cancelled) setSchedule(s);
      })
      .catch((e) => {
        if (!cancelled) setError((e as Error).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex flex-col overflow-y-auto bg-black/50 p-4 backdrop-blur-sm animate-rise sm:p-8"
      onClick={onClose}
    >
      <div
        className="glass m-auto w-full max-w-lg rounded-xl2 p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-display text-xl text-white">Rain Bird's schedule</h2>
            <p className="mt-0.5 text-xs text-moss-100/60">
              Programs A/B/C, read directly off the controller.
            </p>
          </div>
          <button onClick={onClose} className="rounded-full p-2 text-moss-100/60 hover:bg-white/10">
            ✕
          </button>
        </div>

        {loading && (
          <div className="mt-6 flex items-center justify-center gap-2 py-8 text-sm text-moss-100/60">
            <Spinner />
            Reading from the controller…
          </div>
        )}

        {error && !loading && (
          <div className="mt-4 flex items-center justify-between gap-3 rounded-lg border border-red-400/30 bg-red-500/10 px-3 py-2.5 text-sm text-red-300">
            <span>❌ {error}</span>
          </div>
        )}

        {schedule && !loading && (
          <div className="mt-4 space-y-3">
            {schedule.rain_delay_days > 0 && (
              <p className="text-xs text-water-300">
                🌧 Rain delay active: {schedule.rain_delay_days} day
                {schedule.rain_delay_days === 1 ? "" : "s"} remaining
              </p>
            )}
            {schedule.programs.every((p) => !p.configured) && (
              <p className="text-sm text-moss-100/60">
                No programs are set up on the controller.
              </p>
            )}
            {schedule.programs.map((p) => (
              <div
                key={p.program}
                className={`rounded-lg border px-3 py-2.5 ${
                  p.configured
                    ? "border-white/10 bg-black/20"
                    : "border-white/5 bg-black/10 opacity-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <p className="font-medium text-white">{p.name}</p>
                  {p.configured && (
                    <p className="text-xs text-moss-100/60">{p.total_minutes} min total</p>
                  )}
                </div>
                {!p.configured ? (
                  <p className="mt-0.5 text-xs text-moss-100/40">Not programmed</p>
                ) : (
                  <>
                    <p className="mt-0.5 text-xs text-moss-100/70">
                      {humanizeFrequency(p)} · starts {p.starts.map(formatStartTime).join(", ")}
                    </p>
                    <div className="mt-2 space-y-1">
                      {p.zone_durations.map((zd) => (
                        <div
                          key={zd.zone}
                          className="flex items-center justify-between text-xs text-moss-100/80"
                        >
                          <span>{zd.zone_name}</span>
                          <span>{zd.minutes} min</span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
