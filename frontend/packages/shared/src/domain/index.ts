import type { Schemas } from "../api";

/** GET /api/v1/catalog (backend/src/shared/catalog.py). The endpoint is untyped JSON; this mirrors it. */
export interface Option {
  tr: string;
  hint?: string;
}
export interface EquipmentItem {
  tr: string;
  hint: string;
  details: string[] | null;
}
export interface Sport {
  tr: string;
  groups: Array<{ tr: string; items: string[] }>;
  basic: string[];
}
export interface Branch {
  slug: string;
  category: string;
  tr: string;
  variants: Array<{ slug: string; tr: string }>;
}
export interface Catalog {
  goals: Record<string, Option>;
  max_goals: number;
  levels: Record<string, Option>;
  places: Record<string, Option>;
  pain_areas: Record<string, Option>;
  days_per_week: [number, number];
  session_minutes: [number, number];
  sports: Record<string, Sport>;
  equipment: Record<string, EquipmentItem>;
  branch_categories: Record<string, string>;
  branches: Branch[];
  notification_topics: Record<string, Option>;
  notification_channels: string[];
  locked_notifications: string[];
}

export type Me = Schemas["MeOut"];
export type Profile = Schemas["ProfileOut"];
export type ProfileUpdate = Schemas["ProfileUpdateIn"];

/** Same rule as the backend's onboarding suggestion (shared/catalog.py recommend_coach). */
export function recommendCoach(sports: string[], goals: string[]): "lina" | "tempo" | "nova" | "atlas" {
  if (sports.includes("yoga") || sports.includes("pilates") || goals.includes("mobility")) return "lina";
  if (sports.includes("kondisyon") || goals.includes("cardio")) return "tempo";
  if (sports.includes("fatloss") || goals.includes("fat")) return "nova";
  return "atlas";
}

/** 0–4 like the design's meter: length ≥ 10, mixed case, digit, symbol. */
export function passwordStrength(p: string): 0 | 1 | 2 | 3 | 4 {
  if (!p) return 0;
  let s = 0;
  if (p.length >= 10) s++;
  if (/[a-zçğıöşü]/.test(p) && /[A-ZÇĞİÖŞÜ]/.test(p)) s++;
  if (/\d/.test(p)) s++;
  if (/[^A-Za-z0-9çğıöşüÇĞİÖŞÜ]/.test(p)) s++;
  return Math.max(1, s) as 1 | 2 | 3 | 4;
}

/** Where a signed-in account must go before the app: verify the e-mail, then onboarding (web and mobile). */
export function accountGate(me: Me): "/verify-email" | "/onboarding" | null {
  if (!me.user.email_verified) return "/verify-email";
  if (!me.profile.onboarding_completed_at) return "/onboarding";
  return null;
}

/** The backend's {"detail"} as one line for a form alert (string, or the first validation message). */
export function errorText(e: unknown, fallback: string): string {
  const detail = (e as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object" && "msg" in detail[0]) {
    return String((detail[0] as { msg: unknown }).msg);
  }
  return fallback;
}

export const isEmail = (e: string) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e.trim());

/** The colour category of a training day type (design: one colour per kind of day). */
export function dayCategory(dayType: string): "strength" | "health" | "dance" | "yoga" | "cardio" | null {
  if (dayType === "upper") return "strength";
  if (dayType === "lower") return "health";
  if (dayType === "full") return "dance";
  if (dayType === "mobility") return "yoga";
  if (dayType === "cardio" || dayType.startsWith("run")) return "cardio";
  return null;
}

/** "3 × 10 tekrar", "1 × 30 dk · Zon 2"… from an item's dose. */
export function doseText(
  item: {
    sets: number;
    reps?: number | null;
    seconds?: number | null;
    minutes?: number | null;
    zone?: number | null;
  },
  t: { sets: string; reps: string; seconds: string; minutes: string; zone: string },
): string {
  const fillT = (s: string, v: Record<string, string | number>) =>
    s.replace(/\{(\w+)\}/g, (_, k: string) => String(v[k]));
  const dose =
    item.reps != null
      ? fillT(t.reps, { n: item.reps })
      : item.seconds != null
        ? fillT(t.seconds, { n: item.seconds })
        : fillT(t.minutes, { n: item.minutes ?? 0 });
  const base = fillT(t.sets, { sets: item.sets, dose });
  return item.zone ? `${base} · ${fillT(t.zone, { n: item.zone })}` : base;
}

/** "yoga:vinyasa" → "Yoga · Vinyasa", "kuvvet" → "Kuvvet" (falls back to the slug). */
export function branchLabel(catalog: Catalog | undefined, slug: string): string {
  const [b, v] = slug.split(":");
  const branch = catalog?.branches.find((x) => x.slug === b);
  if (!branch) return slug;
  const variant = v ? branch.variants.find((x) => x.slug === v) : undefined;
  return variant ? `${branch.tr} · ${variant.tr}` : branch.tr;
}

/** Map area as the API takes it. */
export type Bbox = [south: number, west: number, north: number, east: number];
export const MAP_START: Bbox = [40.975, 29.0, 41.005, 29.06]; // Kadıköy
export const MAP_CENTER: [lon: number, lat: number] = [29.03, 40.99];

/** OpenStreetMap raster tiles. Fine for development; production needs a tile provider (the public
 * tile server's usage policy does not cover app traffic). */
export const OSM_STYLE = {
  version: 8 as const,
  sources: {
    osm: {
      type: "raster" as const,
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution: "© OpenStreetMap katkıcıları",
    },
  },
  layers: [{ id: "osm", type: "raster" as const, source: "osm" }],
};

/** Keeps a map request within the API's limit (one degree per side), around the same centre. */
export function clampBbox([s, w, n, e]: Bbox): Bbox {
  const cy = (s + n) / 2;
  const cx = (w + e) / 2;
  return [Math.max(s, cy - 0.49), Math.max(w, cx - 0.49), Math.min(n, cy + 0.49), Math.min(e, cx + 0.49)];
}

/** Valid Turkish national ID (the same checksum the server applies). */
export function validNationalId(v: string): boolean {
  if (!/^[1-9]\d{10}$/.test(v)) return false;
  const d = [...v].map(Number);
  const odd = d[0]! + d[2]! + d[4]! + d[6]! + d[8]!;
  const even = d[1]! + d[3]! + d[5]! + d[7]!;
  return (odd * 7 - even) % 10 === d[9] && d.slice(0, 10).reduce((a, b) => a + b, 0) % 10 === d[10];
}

/** The room is open from 15 minutes before the start until 15 minutes after the end (as on the server). */
export function roomOpen(startsAt: string, minutes: number, now = Date.now()): boolean {
  const start = new Date(startsAt).getTime();
  return now >= start - 15 * 60_000 && now <= start + (minutes + 15) * 60_000;
}

/** Valid Turkish IBAN (TR + 24 digits, mod 97), the same check as the server. */
export function validIban(raw: string): boolean {
  const s = raw.replace(/\s/g, "").toUpperCase();
  if (!/^TR\d{24}$/.test(s)) return false;
  const moved = s.slice(4) + s.slice(0, 4);
  let rem = 0;
  for (const ch of moved) {
    const v = /\d/.test(ch) ? ch : String(ch.charCodeAt(0) - 55);
    for (const d of v) rem = (rem * 10 + Number(d)) % 97;
  }
  return rem === 1;
}

/** kuruş → "650" or "650,50" (Turkish formatting). */
export function lira(kurus: number): string {
  return (kurus / 100).toLocaleString("tr-TR", {
    minimumFractionDigits: kurus % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  });
}

/** A trainer lesson plan (library or own); the API types `blocks` loosely. */
export type Lesson = {
  lesson_id: string;
  status: string;
  owned: boolean;
  library: boolean;
  branch: string;
  variant: string | null;
  level: string;
  minutes: number;
  place: string;
  title: string;
  blurb: string;
  blocks: { name: string; minutes: number; moves: { name: string; dose: string }[] }[];
  notice: boolean;
  based_on: string | null;
};

/** What the rule-based assistant and animation studio understand (they read Turkish only). */
export const ASSISTANT_STARTERS = ["Derslerimi analiz et", "Bana ne ekleyebilirim?", "Yeni ders planı yaz"];
export const ANIMATION_STARTERS = [
  "Warrior II animasyonu yap",
  "Squat tekniğini göster",
  "Yavaşlat",
  "Renkli yap",
];

export const SHORTS_MAX_BYTES = 500 * 1024 * 1024;

/** The range the editor opens with when the analysis found no highlight. */
export function defaultRange(source: { title: string; duration_s: number | null }) {
  return { start: 0, end: Math.min(30, Math.floor(source.duration_s ?? 0)), title: source.title };
}
