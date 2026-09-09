import type { ZoneType } from "./types";

interface Meta {
  label: string;
  glyph: string; // emoji glyph, tinted by the card
  accent: string; // css color for ring/glow
  hint: string;
}

export const ZONE_META: Record<ZoneType, Meta> = {
  spray: { label: "Pop-up spray", glyph: "💦", accent: "var(--color-water-400)", hint: "Fixed spray heads" },
  rotor: { label: "Rotor", glyph: "🌀", accent: "var(--color-water-500)", hint: "Gear-drive rotors" },
  drip: { label: "Drip", glyph: "💧", accent: "var(--color-moss-400)", hint: "Garden / orchard drip" },
  bubbler: { label: "Bubbler", glyph: "🫧", accent: "var(--color-moss-300)", hint: "Trees & shrubs" },
  unknown: { label: "Unconfigured", glyph: "🌱", accent: "var(--color-moss-600)", hint: "Set a type" },
};

export const ZONE_TYPE_ORDER: ZoneType[] = ["spray", "rotor", "drip", "bubbler", "unknown"];

export function fmtCountdown(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r.toString().padStart(2, "0")}`;
}
