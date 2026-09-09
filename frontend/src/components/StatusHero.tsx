import type { Status, Zone } from "../types";
import { fmtCountdown } from "../zoneMeta";

interface Props {
  status: Status | null;
  zones: Zone[];
  countdown: number;
  onStop: () => void;
  busy: boolean;
}

function ConnBadge({ status }: { status: Status | null }) {
  let label = "Connecting…";
  let dot = "bg-sun-400";
  if (status) {
    if (status.connected) {
      label = status.model ? `${status.model} · online` : "Online";
      dot = "bg-moss-400";
    } else if (!status.configured) {
      label = "Controller not configured";
      dot = "bg-clay-400";
    } else {
      label = "Controller offline";
      dot = "bg-clay-400";
    }
  }
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-black/20 px-3 py-1 text-xs text-moss-100/80">
      <span className={`h-2 w-2 rounded-full ${dot} ${status?.connected ? "animate-breathe" : ""}`} />
      {label}
    </span>
  );
}

export function StatusHero({ status, zones, countdown, onStop, busy }: Props) {
  const watering = status?.is_irrigating && status.active_zone != null;
  const activeZone = zones.find((z) => z.number === status?.active_zone);
  const activeName = activeZone?.name ?? (status?.active_zone ? `Zone ${status.active_zone}` : "");

  return (
    <section className="glass animate-rise rounded-xl2 p-6 sm:p-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-white sm:text-4xl">
            Verdant
          </h1>
          <p className="mt-1 text-sm text-moss-100/70">
            {zones.length} zones · unlimited schedules
          </p>
        </div>
        <ConnBadge status={status} />
      </div>

      <div className="mt-6">
        {watering ? (
          <div className="animate-rise">
            <div className="flex items-end justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-widest text-water-300">Now watering</p>
                <p className="mt-1 font-display text-2xl text-white sm:text-3xl">
                  {activeName}
                </p>
              </div>
              <div className="text-right">
                <p className="font-display text-4xl tabular-nums text-water-300 sm:text-5xl">
                  {fmtCountdown(countdown)}
                </p>
                <p className="text-xs text-moss-100/60">remaining</p>
              </div>
            </div>
            <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-black/30">
              <div className="watering-wave h-full w-full" />
            </div>
            <button
              onClick={onStop}
              disabled={busy}
              className="mt-5 inline-flex items-center gap-2 rounded-full bg-clay-400 px-5 py-2.5 text-sm font-semibold text-moss-900 shadow-lg transition hover:brightness-110 active:scale-95 disabled:opacity-50"
            >
              ■ Stop watering
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-3 text-moss-100/70">
            <span className="text-2xl">🌿</span>
            <p>
              All quiet. Tap a zone below to run it manually
              {status?.rain_sensor_active ? " · rain sensor active" : ""}
              {status && status.rain_delay_days > 0
                ? ` · rain delay ${status.rain_delay_days}d`
                : ""}
              .
            </p>
          </div>
        )}
      </div>

      {status && !status.connected && status.error && (
        <p className="mt-4 rounded-xl border border-clay-400/30 bg-clay-400/10 px-4 py-2 text-xs text-clay-400">
          {status.error}
        </p>
      )}
    </section>
  );
}
