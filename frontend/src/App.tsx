import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Status, Zone, ZoneUpdate } from "./types";
import { Droplets } from "./components/Droplets";
import { StatusHero } from "./components/StatusHero";
import { ZoneCard } from "./components/ZoneCard";
import { ZoneConfigModal } from "./components/ZoneConfigModal";
import { SettingsView } from "./components/SettingsView";
import { SchedulesView } from "./components/SchedulesView";
import { UsageView } from "./components/UsageView";
import { LogsView } from "./components/LogsView";

export function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [countdown, setCountdown] = useState(0);
  const [busy, setBusy] = useState(false);
  const [configZone, setConfigZone] = useState<Zone | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [view, setView] = useState<"home" | "settings" | "schedules" | "usage" | "logs">(
    "home",
  );
  const activeRef = useRef<number | null>(null);

  const flash = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3200);
  };

  const loadZones = useCallback(async () => {
    try {
      setZones(await api.getZones());
    } catch (e) {
      flash((e as Error).message);
    }
  }, []);

  const pollStatus = useCallback(async () => {
    try {
      const s = await api.getStatus();
      setStatus(s);
      // Resync countdown when the active zone or remaining time changes.
      if (s.active_zone !== activeRef.current) {
        activeRef.current = s.active_zone;
        setCountdown(s.remaining_seconds);
      } else if (Math.abs(s.remaining_seconds - countdown) > 3) {
        setCountdown(s.remaining_seconds);
      }
    } catch {
      /* transient */
    }
  }, [countdown]);

  useEffect(() => {
    loadZones();
  }, [loadZones]);

  useEffect(() => {
    pollStatus();
    const id = window.setInterval(pollStatus, 3000);
    return () => window.clearInterval(id);
  }, [pollStatus]);

  // Smooth 1s local countdown between polls.
  useEffect(() => {
    if (!status?.is_irrigating) return;
    const id = window.setInterval(() => setCountdown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearInterval(id);
  }, [status?.is_irrigating]);

  async function startZone(number: number, minutes: number) {
    setBusy(true);
    try {
      await api.startZone(number, minutes);
      flash(`Running zone ${number} for ${minutes} min`);
      await pollStatus();
    } catch (e) {
      flash((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function stopAll() {
    setBusy(true);
    try {
      await api.stopAll();
      flash("Stopped");
      await pollStatus();
    } catch (e) {
      flash((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function saveZone(update: ZoneUpdate) {
    if (!configZone) return;
    const updated = await api.patchZone(configZone.number, update);
    setZones((zs) => zs.map((z) => (z.number === updated.number ? updated : z)));
    flash(`Saved ${updated.name}`);
  }

  async function syncZones() {
    setSyncing(true);
    try {
      setZones(await api.syncZones());
      flash("Zones synced from controller");
    } catch (e) {
      flash((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div className="min-h-dvh">
      <Droplets />
      <main className="mx-auto max-w-5xl px-4 py-6 sm:py-10">
        <nav className="mb-4 flex items-center justify-end gap-2">
          <button
            onClick={() => setView("home")}
            className={`mr-auto rounded-full border border-white/10 px-4 py-2 text-sm transition hover:bg-black/40 ${
              view === "home" ? "bg-black/40 text-white" : "bg-black/20 text-moss-100/80"
            }`}
          >
            🏠 Home
          </button>
          {status?.demo_mode && (
            <span className="rounded-full bg-sun-400/20 px-3 py-1 text-xs font-medium text-sun-400">
              demo mode
            </span>
          )}
          <button
            onClick={() => setView(view === "schedules" ? "home" : "schedules")}
            className={`rounded-full border border-white/10 px-4 py-2 text-sm transition hover:bg-black/40 ${
              view === "schedules" ? "bg-black/40 text-white" : "bg-black/20 text-moss-100/80"
            }`}
          >
            📅 Schedules
          </button>
          <button
            onClick={() => setView(view === "usage" ? "home" : "usage")}
            className={`rounded-full border border-white/10 px-4 py-2 text-sm transition hover:bg-black/40 ${
              view === "usage" ? "bg-black/40 text-white" : "bg-black/20 text-moss-100/80"
            }`}
          >
            📊 Usage
          </button>
          <button
            onClick={() => setView(view === "logs" ? "home" : "logs")}
            className={`rounded-full border border-white/10 px-4 py-2 text-sm transition hover:bg-black/40 ${
              view === "logs" ? "bg-black/40 text-white" : "bg-black/20 text-moss-100/80"
            }`}
          >
            📋 Logs
          </button>
          <button
            onClick={() => setView(view === "settings" ? "home" : "settings")}
            className={`rounded-full border border-white/10 px-4 py-2 text-sm transition hover:bg-black/40 ${
              view === "settings" ? "bg-black/40 text-white" : "bg-black/20 text-moss-100/80"
            }`}
          >
            ⚙ Settings
          </button>
        </nav>

        {view === "settings" ? (
          <SettingsView
            onClose={() => setView("home")}
            onSaved={() => {
              setView("home");
              flash("Settings saved");
              pollStatus();
              loadZones();
            }}
          />
        ) : view === "schedules" ? (
          <SchedulesView zones={zones} onFlash={flash} />
        ) : view === "usage" ? (
          <UsageView onFlash={flash} onGoToSettings={() => setView("settings")} />
        ) : view === "logs" ? (
          <LogsView onFlash={flash} />
        ) : (
        <>
        <StatusHero
          status={status}
          zones={zones}
          countdown={countdown}
          onStop={stopAll}
          busy={busy}
        />

        <div className="mt-8 flex items-center justify-between">
          <h2 className="font-display text-2xl text-white">Zones</h2>
          <button
            onClick={syncZones}
            disabled={syncing}
            className="rounded-full border border-white/10 bg-black/20 px-4 py-2 text-sm text-moss-100/80 transition hover:bg-black/40 disabled:opacity-50"
          >
            {syncing ? "Syncing…" : "↻ Sync from controller"}
          </button>
        </div>

        {zones.length === 0 ? (
          <div className="glass mt-4 rounded-xl2 p-10 text-center">
            <p className="text-4xl">🌱</p>
            <p className="mt-3 text-moss-100/80">No zones yet.</p>
            <p className="mt-1 text-sm text-moss-100/55">
              Connect your controller, then tap <b>Sync from controller</b> to pull in your stations.
            </p>
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {zones.map((z, i) => (
              <div key={z.number} className="animate-rise" style={{ animationDelay: `${i * 40}ms` }}>
                <ZoneCard
                  zone={z}
                  isActive={status?.active_zone === z.number && !!status?.is_irrigating}
                  remaining={countdown}
                  disabled={busy}
                  onStart={(m) => startZone(z.number, m)}
                  onStop={stopAll}
                  onConfig={() => setConfigZone(z)}
                />
              </div>
            ))}
          </div>
        )}

        <div className="mt-8 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <button
            onClick={() => setView("schedules")}
            className="glass rounded-xl2 p-6 text-left transition hover:-translate-y-0.5"
          >
            <div className="flex items-center gap-3">
              <span className="text-2xl">📅</span>
              <h2 className="font-display text-xl text-white">Schedules</h2>
              <span className="ml-auto rounded-full bg-moss-500/20 px-3 py-1 text-xs text-moss-300">
                manage →
              </span>
            </div>
            <p className="mt-2 text-sm text-moss-100/60">
              Unlimited schedules, run one zone at a time by Verdant's own
              queue — days-of-week, intervals, odd/even, and rain-skip.
            </p>
          </button>
          <button
            onClick={() => setView("usage")}
            className="glass rounded-xl2 p-6 text-left transition hover:-translate-y-0.5"
          >
            <div className="flex items-center gap-3">
              <span className="text-2xl">📊</span>
              <h2 className="font-display text-xl text-white">Water usage</h2>
              <span className="ml-auto rounded-full bg-water-500/20 px-3 py-1 text-xs text-water-300">
                view →
              </span>
            </div>
            <p className="mt-2 text-sm text-moss-100/60">
              Gallons per zone and day, estimated from runtime and
              calibrated against your real utility bill.
            </p>
          </button>
        </div>

        <footer className="mt-10 text-center text-xs text-moss-100/40">
          Verdant · self-hosted Rain Bird control
        </footer>
        </>
        )}
      </main>

      {configZone && (
        <ZoneConfigModal
          zone={configZone}
          onClose={() => setConfigZone(null)}
          onSave={saveZone}
        />
      )}

      {toast && (
        <div className="fixed bottom-5 left-1/2 z-[60] -translate-x-1/2 animate-rise rounded-full border border-white/10 bg-moss-900/90 px-5 py-2.5 text-sm text-moss-50 shadow-xl backdrop-blur">
          {toast}
        </div>
      )}
    </div>
  );
}
