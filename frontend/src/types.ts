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

export interface TestResult {
  ok: boolean;
  model?: string;
  max_zones?: number;
  programs?: number;
  zones?: number[];
  error?: string;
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
