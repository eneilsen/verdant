import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { LogEntry } from "../types";

interface Props {
  onFlash: (msg: string) => void;
}

const LEVELS = ["ALL", "INFO", "WARNING", "ERROR"] as const;
const POLL_MS = 2000;

const LEVEL_COLOR: Record<string, string> = {
  DEBUG: "text-moss-100/40",
  INFO: "text-moss-100/75",
  WARNING: "text-sun-400",
  ERROR: "text-clay-400",
  CRITICAL: "text-clay-400",
};

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function LogsView({ onFlash }: Props) {
  const [level, setLevel] = useState<string>("ALL");
  const [q, setQ] = useState("");
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const [live, setLive] = useState(true);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);

  const load = useCallback(async () => {
    try {
      const res = await api.getLogs({
        level: level === "ALL" ? undefined : level,
        q: q || undefined,
        limit: 500,
      });
      setEntries(res.entries);
    } catch (e) {
      onFlash((e as Error).message);
    }
  }, [level, q, onFlash]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(load, POLL_MS);
    return () => window.clearInterval(id);
  }, [live, load]);

  // Keep the view pinned to the newest line unless the user scrolled up to
  // read older ones -- resumes automatically once they scroll back down.
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickToBottomRef.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [entries]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  }

  async function handleClear() {
    try {
      await api.clearLogs();
      setEntries([]);
      onFlash("Logs cleared");
    } catch (e) {
      onFlash((e as Error).message);
    }
  }

  const downloadHref = (() => {
    const params = new URLSearchParams();
    if (level !== "ALL") params.set("level", level);
    if (q) params.set("q", q);
    const qs = params.toString();
    return qs ? `/api/logs/download?${qs}` : "/api/logs/download";
  })();

  return (
    <section className="animate-rise">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-2xl text-white">Logs</h2>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setLive((v) => !v)}
            className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition ${
              live
                ? "bg-moss-500/20 text-moss-300"
                : "bg-black/25 text-moss-100/60 hover:bg-black/40"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${live ? "bg-moss-400 animate-breathe" : "bg-moss-100/40"}`}
            />
            {live ? "Live" : "Paused"}
          </button>
        </div>
      </div>

      <div className="glass mt-4 rounded-xl2 p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-2">
          {LEVELS.map((l) => (
            <button
              key={l}
              onClick={() => setLevel(l)}
              className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                level === l
                  ? "bg-moss-500 text-white"
                  : "bg-black/25 text-moss-100/70 hover:bg-black/40"
              }`}
            >
              {l}
            </button>
          ))}
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="filter…"
            className="min-w-0 flex-1 rounded-full border border-white/10 bg-black/25 px-3 py-1.5 text-xs text-white outline-none focus:border-moss-400"
          />
          <a
            href={downloadHref}
            className="rounded-full bg-black/25 px-3 py-1.5 text-xs font-medium text-moss-100/80 hover:bg-black/40"
          >
            ⬇ Download
          </a>
          <button
            onClick={handleClear}
            className="rounded-full bg-black/25 px-3 py-1.5 text-xs font-medium text-moss-100/80 hover:bg-black/40"
          >
            🗑 Clear
          </button>
        </div>

        <div
          ref={scrollRef}
          onScroll={handleScroll}
          className="mt-3 h-[60vh] overflow-y-auto rounded-xl bg-black/40 p-3 font-mono text-xs leading-relaxed"
        >
          {entries.length === 0 ? (
            <p className="p-4 text-center text-moss-100/40">No log entries yet.</p>
          ) : (
            entries.map((e) => (
              <div key={e.seq} className="flex gap-2 whitespace-pre-wrap">
                <span className="shrink-0 text-moss-100/35">{formatTime(e.time)}</span>
                <span className={`shrink-0 font-semibold ${LEVEL_COLOR[e.level] ?? ""}`}>
                  {e.level.padEnd(8)}
                </span>
                <span className="shrink-0 text-moss-100/40">{e.logger}</span>
                <span className="text-moss-100/90">{e.message}</span>
              </div>
            ))
          )}
        </div>

        <p className="mt-2 text-xs text-moss-100/40">
          Kept in memory since the app last started — a restart clears this. Showing up to
          500 of the most recent matching entries.
        </p>
      </div>
    </section>
  );
}
