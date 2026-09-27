import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { DiscoverResult, Settings, SettingsUpdate, TestResult } from "../types";
import { Toggle } from "./Toggle";
import { Spinner } from "./Spinner";

interface Props {
  onSaved: () => void;
  onClose: () => void;
}

const COMMON_TZ = [
  "America/Denver",
  "America/Los_Angeles",
  "America/Chicago",
  "America/New_York",
  "America/Phoenix",
  "UTC",
];

export function SettingsView({ onSaved, onClose }: Props) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [host, setHost] = useState("");
  const [password, setPassword] = useState("");
  const [demo, setDemo] = useState(false);
  const [timezone, setTimezone] = useState("America/Denver");
  const [usage, setUsage] = useState(true);

  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);
  const [saving, setSaving] = useState(false);

  const [discovering, setDiscovering] = useState(false);
  const [discoverResult, setDiscoverResult] = useState<DiscoverResult | null>(null);
  const [discoverError, setDiscoverError] = useState<string | null>(null);
  const [showOtherDevices, setShowOtherDevices] = useState(false);
  const [applyingHost, setApplyingHost] = useState<string | null>(null);

  const restoreInputRef = useRef<HTMLInputElement>(null);
  const [restoring, setRestoring] = useState(false);
  const [restoreMsg, setRestoreMsg] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then((s) => {
      setSettings(s);
      setHost(s.controller_host ?? "");
      setDemo(s.demo_mode);
      setTimezone(s.timezone);
      setUsage(s.usage_tracking_enabled);
    });
  }, []);

  async function test() {
    setTesting(true);
    setResult(null);
    try {
      setResult(await api.testConnection(host || undefined, password || undefined));
    } catch (e) {
      setResult({ ok: false, error: (e as Error).message });
    } finally {
      setTesting(false);
    }
  }

  async function runDiscover() {
    setDiscovering(true);
    setDiscoverResult(null);
    setDiscoverError(null);
    setShowOtherDevices(false);
    try {
      setDiscoverResult(await api.discoverController(password || undefined));
    } catch (e) {
      setDiscoverError((e as Error).message);
    } finally {
      setDiscovering(false);
    }
  }

  async function useDiscovered(candidateHost: string) {
    setHost(candidateHost);
    setApplyingHost(candidateHost);
    try {
      await save(candidateHost);
      setDiscoverResult(null);
    } finally {
      setApplyingHost(null);
    }
  }

  async function handleRestoreFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow picking the same file again later
    if (!file) return;
    if (
      !window.confirm(
        "This REPLACES all zones, schedules, drip lines, run history, and bills " +
          "with the backup's contents. This can't be undone. Continue?",
      )
    ) {
      return;
    }
    setRestoring(true);
    setRestoreMsg(null);
    try {
      const data = JSON.parse(await file.text());
      const result = await api.importBackup(data);
      const summary = Object.entries(result.restored)
        .filter(([, count]) => count > 0)
        .map(([table, count]) => `${count} ${table.replace(/_/g, " ")}`)
        .join(", ");
      setRestoreMsg(`✅ Restored: ${summary || "nothing (empty backup)"}`);
      onSaved(); // reload the rest of the app's state from the restored DB
    } catch (e) {
      setRestoreMsg(`❌ ${(e as Error).message}`);
    } finally {
      setRestoring(false);
    }
  }

  async function save(hostOverride?: string) {
    setSaving(true);
    try {
      const update: SettingsUpdate = {
        controller_host: (hostOverride ?? host) || null,
        demo_mode: demo,
        timezone,
        usage_tracking_enabled: usage,
      };
      if (password) update.controller_password = password;
      await api.updateSettings(update);
      onSaved();
    } finally {
      setSaving(false);
    }
  }

  const pwPlaceholder = settings?.controller_password_set
    ? "•••••••• (unchanged — type to replace)"
    : "controller device password";

  return (
    <section className="animate-rise">
      <div className="flex items-center justify-between">
        <h2 className="font-display text-2xl text-white">Settings</h2>
        <button
          onClick={onClose}
          className="rounded-full border border-white/10 bg-black/20 px-4 py-2 text-sm text-moss-100/80 transition hover:bg-black/40"
        >
          ← Back
        </button>
      </div>

      {/* Controller */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <h3 className="font-display text-lg text-white">Controller</h3>
        <p className="mt-1 text-sm text-moss-100/60">
          Connect to your Rain Bird controller on the local network.
        </p>

        <label className="mt-4 block text-xs text-moss-100/60">IP address</label>
        <input
          value={host}
          onChange={(e) => setHost(e.target.value)}
          placeholder="192.168.1.59"
          disabled={demo}
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400 disabled:opacity-50"
        />

        <label className="mt-4 block text-xs text-moss-100/60">Device password</label>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder={pwPlaceholder}
          disabled={demo}
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400 disabled:opacity-50"
        />
        <p className="mt-1 text-xs text-moss-100/50">
          The controller password set in the Rain Bird app — not your account login.
        </p>

        <div className="mt-4 flex flex-wrap gap-2">
          <button
            onClick={test}
            disabled={testing || demo}
            className="flex items-center gap-2 rounded-xl border border-water-400/40 bg-water-500/15 px-4 py-2 text-sm font-medium text-water-300 transition hover:bg-water-500/25 disabled:opacity-50"
          >
            {testing && <Spinner className="h-4 w-4" />}
            {testing ? "Testing connection…" : "Test connection"}
          </button>
          <button
            onClick={runDiscover}
            disabled={discovering || demo}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-black/25 px-4 py-2 text-sm font-medium text-moss-100/80 transition hover:bg-black/40 disabled:opacity-50"
          >
            {discovering ? <Spinner className="h-4 w-4" /> : "🔍"}
            {discovering ? "Scanning network…" : "Discover on network"}
          </button>
        </div>
        {discovering && (
          <p className="mt-2 text-xs text-moss-100/40">
            Can take up to a minute — scanning gently rather than fast, so it doesn't
            look like a port-scanning attack to security software.
          </p>
        )}

        {result && (
          <div
            className={`mt-3 flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${
              result.ok
                ? "border-moss-400/40 bg-moss-500/15 text-moss-100"
                : "border-clay-400/40 bg-clay-400/10 text-clay-400"
            }`}
          >
            <div className="flex-1">
              {result.ok ? (
                <>
                  ✅ Connected to <b>{result.model}</b> — {result.max_zones} zones,{" "}
                  {result.programs} built-in programs.
                </>
              ) : (
                <>❌ {result.error}</>
              )}
            </div>
            <button
              onClick={() => setResult(null)}
              aria-label="Dismiss"
              className="shrink-0 rounded-full p-0.5 opacity-60 hover:bg-white/10 hover:opacity-100"
            >
              ✕
            </button>
          </div>
        )}

        {discoverError && (
          <div className="mt-3 flex items-start gap-3 rounded-xl border border-clay-400/40 bg-clay-400/10 px-4 py-3 text-sm text-clay-400">
            <p className="flex-1">❌ {discoverError}</p>
            <button
              onClick={() => setDiscoverError(null)}
              aria-label="Dismiss"
              className="shrink-0 rounded-full p-0.5 opacity-60 hover:bg-white/10 hover:opacity-100"
            >
              ✕
            </button>
          </div>
        )}

        {discoverResult && (() => {
          const matches = discoverResult.candidates.filter((c) => c.confidence !== "unlikely");
          const others = discoverResult.candidates.filter((c) => c.confidence === "unlikely");
          const sortedMatches = [...matches].sort((a, b) =>
            a.confidence === b.confidence ? 0 : a.confidence === "connected" ? -1 : 1,
          );
          return (
            <div className="mt-3 rounded-xl border border-white/10 bg-black/20 px-4 py-3 text-sm">
              <div className="flex items-start gap-3">
                <p className="flex-1 text-xs text-moss-100/50">
                  Scanned {discoverResult.subnet}
                  {discoverResult.candidates.length === 0 && " — nothing responded at all."}
                  {discoverResult.candidates.length > 0 && matches.length === 0 &&
                    " — no Rain Bird controller found."}
                </p>
                <button
                  onClick={() => setDiscoverResult(null)}
                  aria-label="Dismiss"
                  className="shrink-0 rounded-full p-0.5 text-moss-100/60 opacity-60 hover:bg-white/10 hover:opacity-100"
                >
                  ✕
                </button>
              </div>

              {sortedMatches.length > 0 && (
                <div className="mt-2 space-y-2">
                  {sortedMatches.map((c) => {
                    const connected = c.confidence === "connected";
                    return (
                      <div
                        key={c.host}
                        className={`flex items-center justify-between gap-3 rounded-lg px-3 py-2.5 ${
                          connected
                            ? "border border-moss-400/40 bg-moss-500/15"
                            : "border border-water-400/30 bg-water-500/10"
                        }`}
                      >
                        <div>
                          <p className="flex items-center gap-1.5 font-medium text-white">
                            {connected ? "✅" : "🎯"} {c.host}
                          </p>
                          <p className={`text-xs ${connected ? "text-moss-100/80" : "text-water-200/80"}`}>
                            {connected
                              ? `Connected — ${c.model_name}, ${c.max_zones} zones`
                              : c.error}
                          </p>
                        </div>
                        <button
                          onClick={() => useDiscovered(c.host)}
                          disabled={applyingHost === c.host}
                          className={`shrink-0 flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium disabled:opacity-70 ${
                            connected
                              ? "bg-moss-500/25 text-moss-300 hover:bg-moss-500/35"
                              : "bg-water-500/20 text-water-300 hover:bg-water-500/30"
                          }`}
                        >
                          {applyingHost === c.host && <Spinner className="h-3 w-3" />}
                          {applyingHost === c.host ? "Saving…" : "Use this IP"}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}

              {others.length > 0 && (
                <div className="mt-2">
                  <button
                    onClick={() => setShowOtherDevices((v) => !v)}
                    className="text-xs text-moss-100/40 underline-offset-2 hover:text-moss-100/70 hover:underline"
                  >
                    {showOtherDevices ? "Hide" : "Show"} {others.length} other device
                    {others.length === 1 ? "" : "s"} found (unlikely to be Rain Bird)
                  </button>
                  {showOtherDevices && (
                    <div className="mt-2 space-y-1">
                      {others.map((c) => (
                        <p key={c.host} className="text-xs text-moss-100/40">
                          {c.host} — {c.error}
                        </p>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })()}

      </div>

      {/* Demo mode */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <h3 className="font-display text-lg text-white">Demo mode</h3>
        <p className="mt-1 text-sm text-moss-100/60">
          Try the app with a simulated 12-zone controller — no hardware required. Turn
          this off to connect to your real controller above.
        </p>
        <div className="mt-4">
          <Toggle checked={demo} onChange={setDemo} label="Use simulated controller" />
        </div>
      </div>

      {/* Preferences */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <h3 className="font-display text-lg text-white">Preferences</h3>

        <label className="mt-4 block text-xs text-moss-100/60">Timezone</label>
        <select
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          className="mt-1 w-full rounded-xl border border-white/10 bg-black/25 px-3 py-2 text-white outline-none focus:border-moss-400"
        >
          {COMMON_TZ.map((tz) => (
            <option key={tz} value={tz} className="bg-moss-900">
              {tz}
            </option>
          ))}
          {!COMMON_TZ.includes(timezone) && (
            <option value={timezone} className="bg-moss-900">
              {timezone}
            </option>
          )}
        </select>

        <div className="mt-4">
          <Toggle
            checked={usage}
            onChange={setUsage}
            label="Water-usage tracking"
            hint="Estimate gallons per zone and enable analytics. Optional."
          />
        </div>
      </div>

      {/* Backup & restore */}
      <div className="glass mt-4 rounded-xl2 p-6">
        <h3 className="font-display text-lg text-white">Backup &amp; restore</h3>
        <p className="mt-1 text-sm text-moss-100/60">
          Zones, schedules, drip lines, run history, and utility bills — everything except
          your controller password. Save this somewhere safe; if you ever replace your Pi,
          restoring gets you straight back to where you left off.
        </p>

        <div className="mt-4 flex flex-wrap gap-2">
          <a
            href="/api/backup/export"
            className="rounded-xl border border-moss-400/40 bg-moss-500/15 px-4 py-2 text-sm font-medium text-moss-300 transition hover:bg-moss-500/25"
          >
            ⬇ Download backup
          </a>
          <button
            onClick={() => restoreInputRef.current?.click()}
            disabled={restoring}
            className="rounded-xl border border-white/10 bg-black/25 px-4 py-2 text-sm font-medium text-moss-100/80 transition hover:bg-black/40 disabled:opacity-50"
          >
            {restoring ? "Restoring…" : "⬆ Restore from backup"}
          </button>
          <input
            ref={restoreInputRef}
            type="file"
            accept="application/json"
            onChange={handleRestoreFile}
            className="hidden"
          />
        </div>

        {restoreMsg && (
          <p className="mt-3 rounded-xl border border-white/10 bg-black/20 px-4 py-2 text-sm text-moss-100/80">
            {restoreMsg}
          </p>
        )}

        <p className="mt-2 text-xs text-moss-100/40">
          Your controller password is never included — re-enter it above after restoring.
        </p>
      </div>

      <button
        onClick={() => save()}
        disabled={saving}
        className="mt-5 w-full rounded-xl bg-gradient-to-r from-moss-500 to-water-500 py-3 font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95 disabled:opacity-50"
      >
        {saving ? "Saving…" : "Save settings"}
      </button>
    </section>
  );
}
