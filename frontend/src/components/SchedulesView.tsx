import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Schedule, ScheduleInput, QueueItem, Zone } from "../types";
import { BuiltinScheduleModal } from "./BuiltinScheduleModal";
import { ScheduleEditorModal } from "./ScheduleEditorModal";
import { Toggle } from "./Toggle";

interface Props {
  zones: Zone[];
  onFlash: (msg: string) => void;
}

const DAY_LABEL: Record<string, string> = {
  mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun",
};

function humanizeFrequency(s: Schedule): string {
  if (s.frequency === "days_of_week") {
    if (s.days.length === 7) return "Every day";
    if (s.days.length === 0) return "No days selected";
    return s.days.map((d) => DAY_LABEL[d] ?? d).join(", ");
  }
  if (s.frequency === "interval") return `Every ${s.interval_days} day${s.interval_days === 1 ? "" : "s"}`;
  if (s.frequency === "odd") return "Odd calendar days";
  return "Even calendar days";
}

function formatNextRun(iso: string | null): string {
  if (!iso) return "Not scheduled";
  const d = new Date(iso);
  return d.toLocaleString(undefined, {
    weekday: "short", hour: "numeric", minute: "2-digit",
  });
}

function formatStartTime(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const d = new Date();
  d.setHours(h, m, 0, 0);
  return d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export function SchedulesView({ zones, onFlash }: Props) {
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [editing, setEditing] = useState<Schedule | null>(null);
  const [creating, setCreating] = useState(false);
  const [showBuiltin, setShowBuiltin] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      setSchedules(await api.getSchedules());
    } catch (e) {
      onFlash((e as Error).message);
    }
  }, [onFlash]);

  const loadQueue = useCallback(async () => {
    try {
      setQueue(await api.getQueue());
    } catch {
      /* transient */
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    loadQueue();
    const id = window.setInterval(loadQueue, 5000);
    return () => window.clearInterval(id);
  }, [loadQueue]);

  async function toggleEnabled(s: Schedule) {
    setBusyId(s.id);
    try {
      await api.updateSchedule(s.id, { enabled: !s.enabled });
      await load();
    } catch (e) {
      onFlash((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function runNow(s: Schedule) {
    setBusyId(s.id);
    try {
      await api.runScheduleNow(s.id);
      onFlash(`Running "${s.name}" now`);
      await loadQueue();
    } catch (e) {
      onFlash((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function remove(s: Schedule) {
    if (!window.confirm(`Delete "${s.name}"? This can't be undone.`)) return;
    setBusyId(s.id);
    try {
      await api.deleteSchedule(s.id);
      onFlash(`Deleted "${s.name}"`);
      await load();
    } catch (e) {
      onFlash((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function handleSave(input: ScheduleInput) {
    if (editing) {
      await api.updateSchedule(editing.id, input);
      onFlash(`Saved "${input.name}"`);
    } else {
      await api.createSchedule(input);
      onFlash(`Created "${input.name}"`);
    }
    await load();
  }

  return (
    <section className="animate-rise">
      <div className="flex items-center justify-between">
        <h2 className="font-display text-2xl text-white">Schedules</h2>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowBuiltin(true)}
            className="rounded-full border border-white/10 bg-black/20 px-4 py-2 text-sm text-moss-100/80 transition hover:bg-black/40"
          >
            🌧 Rain Bird's schedule
          </button>
          <button
            onClick={() => setCreating(true)}
            className="rounded-full bg-gradient-to-r from-moss-500 to-water-500 px-4 py-2 text-sm font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95"
          >
            + New schedule
          </button>
        </div>
      </div>

      {queue.length > 0 && (
        <div className="glass mt-4 rounded-xl2 p-4">
          <p className="text-xs uppercase tracking-widest text-water-300">Up next</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {queue.map((q, i) => (
              <span key={i} className="inline-flex items-center gap-1">
                <span
                  className={`rounded-full px-3 py-1 text-sm ${
                    q.status === "running"
                      ? "bg-moss-500 text-white"
                      : "bg-black/25 text-moss-100/70"
                  }`}
                >
                  {q.zone_name} · {q.minutes}m
                </span>
                {i < queue.length - 1 && <span className="text-moss-100/40">→</span>}
              </span>
            ))}
          </div>
        </div>
      )}

      {schedules.length === 0 ? (
        <div className="glass mt-4 rounded-xl2 p-10 text-center">
          <p className="text-4xl">📅</p>
          <p className="mt-3 text-moss-100/80">No schedules yet.</p>
          <p className="mt-1 text-sm text-moss-100/55">
            Create as many as you want — Verdant runs them by queueing zones,
            not by using the controller's limited built-in programs.
          </p>
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
          {schedules.map((s) => (
            <div
              key={s.id}
              className={`glass rounded-3xl p-5 transition ${!s.enabled ? "opacity-55" : ""}`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-display text-lg text-white">{s.name}</p>
                  <p className="mt-0.5 text-sm text-moss-100/60">
                    {formatStartTime(s.start_time)} · {humanizeFrequency(s)}
                  </p>
                </div>
                <Toggle checked={s.enabled} onChange={() => toggleEnabled(s)} label="" />
              </div>

              <p className="mt-2 text-xs text-water-300">
                Next: {formatNextRun(s.next_run)}
              </p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {s.zones.map((z, i) => (
                  <span
                    key={i}
                    className="rounded-full bg-black/25 px-2.5 py-1 text-xs text-moss-100/75"
                  >
                    {z.zone_name} · {z.duration_minutes}m
                  </span>
                ))}
              </div>

              <div className="mt-3 flex items-center gap-3 text-xs text-moss-100/50">
                <span>{s.total_minutes} min total</span>
                {s.estimated_gallons != null && <span>~{s.estimated_gallons} gal</span>}
                {s.seasonal_adjust_pct !== 100 && <span>{s.seasonal_adjust_pct}% adjust</span>}
                {!s.skip_if_rain && <span>ignores rain</span>}
              </div>

              <div className="mt-4 flex items-center gap-2">
                <button
                  onClick={() => runNow(s)}
                  disabled={busyId === s.id}
                  className="rounded-full bg-water-500/20 px-3 py-1.5 text-xs font-medium text-water-300 transition hover:bg-water-500/30 disabled:opacity-50"
                >
                  ▶ Run now
                </button>
                <button
                  onClick={() => setEditing(s)}
                  className="rounded-full bg-black/25 px-3 py-1.5 text-xs text-moss-100/70 transition hover:bg-black/40"
                >
                  Edit
                </button>
                <button
                  onClick={() => remove(s)}
                  disabled={busyId === s.id}
                  className="ml-auto rounded-full p-1.5 text-clay-400 transition hover:bg-white/10 disabled:opacity-50"
                  aria-label={`Delete ${s.name}`}
                >
                  🗑
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {(creating || editing) && (
        <ScheduleEditorModal
          zones={zones}
          schedule={editing}
          onClose={() => {
            setCreating(false);
            setEditing(null);
          }}
          onSave={handleSave}
        />
      )}

      {showBuiltin && (
        <BuiltinScheduleModal
          onClose={() => setShowBuiltin(false)}
          onImported={(message) => {
            load();
            onFlash(message);
          }}
        />
      )}
    </section>
  );
}
