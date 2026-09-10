import { useEffect, useState } from "react";
import { api } from "../api";
import type { Settings, SettingsUpdate, TestResult } from "../types";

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

function Toggle({ checked, onChange, label, hint }: {
  checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string;
}) {
  return (
    <label className="flex items-center justify-between gap-4 rounded-xl bg-black/20 px-4 py-3">
      <span>
        <span className="text-sm text-moss-100/90">{label}</span>
        {hint && <span className="mt-0.5 block text-xs text-moss-100/50">{hint}</span>}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition ${
          checked ? "bg-moss-500" : "bg-white/15"
        }`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${
            checked ? "left-[22px]" : "left-0.5"
          }`}
        />
      </button>
    </label>
  );
}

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

  async function save() {
    setSaving(true);
    try {
      const update: SettingsUpdate = {
        controller_host: host || null,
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

        <div className="mt-4">
          <button
            onClick={test}
            disabled={testing || demo}
            className="rounded-xl border border-water-400/40 bg-water-500/15 px-4 py-2 text-sm font-medium text-water-300 transition hover:bg-water-500/25 disabled:opacity-50"
          >
            {testing ? "Testing…" : "Test connection"}
          </button>

          {result && (
            <div
              className={`mt-3 rounded-xl border px-4 py-3 text-sm ${
                result.ok
                  ? "border-moss-400/40 bg-moss-500/15 text-moss-100"
                  : "border-clay-400/40 bg-clay-400/10 text-clay-400"
              }`}
            >
              {result.ok ? (
                <>
                  ✅ Connected to <b>{result.model}</b> — {result.max_zones} zones,{" "}
                  {result.programs} built-in programs.
                </>
              ) : (
                <>❌ {result.error}</>
              )}
            </div>
          )}
        </div>

        <div className="mt-4">
          <Toggle
            checked={demo}
            onChange={setDemo}
            label="Demo mode"
            hint="Use a simulated 12-zone controller (no hardware). Turn off to use the real one above."
          />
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

      <button
        onClick={save}
        disabled={saving}
        className="mt-5 w-full rounded-xl bg-gradient-to-r from-moss-500 to-water-500 py-3 font-semibold text-white shadow-lg transition hover:brightness-110 active:scale-95 disabled:opacity-50"
      >
        {saving ? "Saving…" : "Save settings"}
      </button>
    </section>
  );
}
