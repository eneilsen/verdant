import type {
  DiscoverResult,
  DripSegmentInput,
  DripSegmentsResponse,
  QueueItem,
  Schedule,
  ScheduleInput,
  Settings,
  SettingsUpdate,
  Status,
  TestResult,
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
};
