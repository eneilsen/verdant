import type {
  BackupImportResult,
  BuiltinImportResult,
  BuiltinSchedule,
  CalibrationResult,
  DiscoverResult,
  DripSegmentInput,
  DripSegmentsResponse,
  LogEntry,
  QueueItem,
  Schedule,
  ScheduleInput,
  Settings,
  SettingsUpdate,
  Status,
  TestResult,
  UsageSummary,
  UtilityBill,
  UtilityBillInput,
  Zone,
  ZoneUpdate,
} from "./types";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getStatus: () => fetch("/api/status").then((r) => json<Status>(r)),
  getZones: () => fetch("/api/zones").then((r) => json<Zone[]>(r)),
  syncZones: () =>
    fetch("/api/zones/sync", { method: "POST" }).then((r) => json<Zone[]>(r)),
  patchZone: (number: number, update: ZoneUpdate) =>
    fetch(`/api/zones/${number}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }).then((r) => json<Zone>(r)),
  startZone: (zone_number: number, minutes: number) =>
    fetch("/api/control/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zone_number, minutes }),
    }).then((r) => json<{ ok: boolean; run_id: number }>(r)),
  stopAll: () =>
    fetch("/api/control/stop", { method: "POST" }).then((r) =>
      json<{ ok: boolean }>(r),
    ),
  getSettings: () => fetch("/api/settings").then((r) => json<Settings>(r)),
  updateSettings: (update: SettingsUpdate) =>
    fetch("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }).then((r) => json<Settings>(r)),
  testConnection: (host?: string, password?: string) =>
    fetch("/api/settings/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ host, password }),
    }).then((r) => json<TestResult>(r)),
  discoverController: (password?: string, subnet?: string) =>
    fetch("/api/settings/discover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password, subnet }),
    }).then((r) => json<DiscoverResult>(r)),

  getSchedules: () => fetch("/api/schedules").then((r) => json<Schedule[]>(r)),
  createSchedule: (input: ScheduleInput) =>
    fetch("/api/schedules", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    }).then((r) => json<Schedule>(r)),
  updateSchedule: (id: number, input: Partial<ScheduleInput>) =>
    fetch(`/api/schedules/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    }).then((r) => json<Schedule>(r)),
  deleteSchedule: (id: number) =>
    fetch(`/api/schedules/${id}`, { method: "DELETE" }).then((r) =>
      json<{ ok: boolean }>(r),
    ),
  runScheduleNow: (id: number) =>
    fetch(`/api/schedules/${id}/run_now`, { method: "POST" }).then((r) =>
      json<{ ok: boolean }>(r),
    ),
  getQueue: () => fetch("/api/schedules/queue").then((r) => json<QueueItem[]>(r)),
  getBuiltinSchedule: () =>
    fetch("/api/control/builtin-schedule").then((r) => json<BuiltinSchedule>(r)),
  importBuiltinSchedule: () =>
    fetch("/api/schedules/import-builtin", { method: "POST" }).then((r) =>
      json<BuiltinImportResult>(r),
    ),

  getDripSegments: (zoneNumber: number) =>
    fetch(`/api/zones/${zoneNumber}/drip-segments`).then((r) =>
      json<DripSegmentsResponse>(r),
    ),
  saveDripSegments: (zoneNumber: number, segments: DripSegmentInput[]) =>
    fetch(`/api/zones/${zoneNumber}/drip-segments`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(segments),
    }).then((r) => json<DripSegmentsResponse>(r)),

  getUsageSummary: (days: number) =>
    fetch(`/api/usage/summary?days=${days}`).then((r) => json<UsageSummary>(r)),
  getBills: () => fetch("/api/usage/bills").then((r) => json<UtilityBill[]>(r)),
  createBill: (input: UtilityBillInput) =>
    fetch("/api/usage/bills", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    }).then((r) => json<UtilityBill>(r)),
  deleteBill: (id: number) =>
    fetch(`/api/usage/bills/${id}`, { method: "DELETE" }).then((r) =>
      json<{ ok: boolean }>(r),
    ),
  calibrateBill: (id: number) =>
    fetch(`/api/usage/bills/${id}/calibrate`, { method: "POST" }).then((r) =>
      json<CalibrationResult>(r),
    ),

  importBackup: (data: unknown) =>
    fetch("/api/backup/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => json<BackupImportResult>(r)),

  getLogs: (opts: { level?: string; q?: string; limit?: number } = {}) => {
    const params = new URLSearchParams();
    if (opts.level) params.set("level", opts.level);
    if (opts.q) params.set("q", opts.q);
    params.set("limit", String(opts.limit ?? 500));
    return fetch(`/api/logs?${params}`).then((r) => json<{ entries: LogEntry[] }>(r));
  },
  clearLogs: () => fetch("/api/logs", { method: "DELETE" }).then((r) => json<{ ok: boolean }>(r)),
};
