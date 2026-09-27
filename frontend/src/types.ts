export type ZoneType = "spray" | "rotor" | "drip" | "bubbler" | "unknown";

export interface Status {
  configured: boolean;
  connected: boolean;
  demo_mode: boolean;
  error: string | null;
  model: string | null;
  max_zones: number | null;
  is_irrigating: boolean;
  active_zone: number | null;
  remaining_seconds: number;
  rain_sensor_active: boolean;
  rain_delay_days: number;
}

export interface Zone {
  id: number | null;
  number: number;
  name: string;
  zone_type: ZoneType;
  enabled: boolean;
  head_count: number | null;
  per_head_gpm: number | null;
  zone_total_gph: number | null;
  flow_gpm_override: number | null;
  resolved_flow_gpm: number;
  calibration_factor: number;
  notes: string;
}

export type ScheduleFrequency = "days_of_week" | "interval" | "odd" | "even";

export interface ScheduleZoneIn {
  zone_number: number;
  duration_minutes: number;
}

export interface ScheduleZoneRead extends ScheduleZoneIn {
  zone_name: string;
  order_index: number;
}

export interface Schedule {
  id: number;
  name: string;
  enabled: boolean;
  start_time: string; // "HH:MM"
  frequency: ScheduleFrequency;
  days: string[]; // ["mon","tue",...]
  interval_days: number | null;
  anchor_date: string | null; // "YYYY-MM-DD"
  seasonal_adjust_pct: number;
  skip_if_rain: boolean;
  zones: ScheduleZoneRead[];
  total_minutes: number;
  estimated_gallons: number | null;
  next_run: string | null; // ISO datetime
}

export interface ScheduleInput {
  name: string;
  enabled: boolean;
  start_time: string;
  frequency: ScheduleFrequency;
  days: string[];
  interval_days: number | null;
  anchor_date: string | null;
  seasonal_adjust_pct: number;
  skip_if_rain: boolean;
  zones: ScheduleZoneIn[];
}

export interface QueueItem {
  schedule_id: number;
  schedule_name: string;
  zone_number: number;
  zone_name: string;
  minutes: number;
  status: "running" | "queued";
}

export interface ZoneUsage {
  zone_number: number;
  zone_name: string;
  gallons: number;
  minutes: number;
  run_count: number;
}

export interface DayUsage {
  day: string; // "YYYY-MM-DD"
  gallons: number;
}

export interface UsageSummary {
  start: string;
  end: string;
  total_gallons: number;
  by_zone: ZoneUsage[];
  by_day: DayUsage[];
}

export interface UtilityBillInput {
  period_start: string; // "YYYY-MM-DD"
  period_end: string; // "YYYY-MM-DD"
  gallons: number;
  cost: number | null;
  notes: string;
}

export interface UtilityBill extends UtilityBillInput {
  id: number;
  estimated_gallons: number | null;
}

export interface CalibrationResult {
  bill_id: number;
  metered_gallons: number;
  estimated_gallons: number;
  factor: number;
  sample_runs: number;
  zones_updated: number;
}

export type LogLevel = "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL";

export interface LogEntry {
  seq: number;
  time: string; // ISO
  level: LogLevel;
  logger: string;
  message: string;
}

export interface Settings {
  controller_host: string | null;
  controller_password_set: boolean;
  demo_mode: boolean;
  timezone: string;
  usage_tracking_enabled: boolean;
}

export interface SettingsUpdate {
  controller_host?: string | null;
  controller_password?: string | null;
  demo_mode?: boolean;
  timezone?: string;
  usage_tracking_enabled?: boolean;
}

export type DiscoveryConfidence = "connected" | "confirmed" | "unlikely";

export interface DiscoveredController {
  host: string;
  password_ok: boolean;
  confidence: DiscoveryConfidence;
  model_name: string | null;
  max_zones: number | null;
  error: string | null;
}

export interface DiscoverResult {
  subnet: string;
  candidates: DiscoveredController[];
}

export interface BuiltinZoneDuration {
  zone: number;
  zone_name: string;
  minutes: number;
}

export interface BuiltinProgram {
  program: number;
  name: string;
  configured: boolean;
  frequency: "custom" | "cyclic" | "odd" | "even";
  days_of_week: string[];
  interval_days: number | null;
  starts: string[]; // ["06:00", ...]
  zone_durations: BuiltinZoneDuration[];
  total_minutes: number;
}

export interface BuiltinSchedule {
  programs: BuiltinProgram[];
  rain_delay_days: number;
}

export interface BackupImportResult {
  ok: boolean;
  restored: Record<string, number>;
}

export interface BuiltinImportResult {
  created: Schedule[];
  skipped: string[];
}

export interface TestResult {
  ok: boolean;
  model?: string;
  max_zones?: number;
  programs?: number;
  zones?: number[];
  error?: string;
}

export interface DripSegmentInput {
  label: string;
  emitter_gph: number;
  emitter_count: number;
}

export interface DripSegment extends DripSegmentInput {
  id: number;
  order_index: number;
  subtotal_gph: number;
}

export interface DripSegmentsResponse {
  segments: DripSegment[];
  total_gph: number;
}

export interface ZoneUpdate {
  name?: string;
  zone_type?: ZoneType;
  enabled?: boolean;
  head_count?: number | null;
  per_head_gpm?: number | null;
  zone_total_gph?: number | null;
  flow_gpm_override?: number | null;
  notes?: string;
}
