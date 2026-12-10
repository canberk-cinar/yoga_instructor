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

export const isEmail = (e: string) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e.trim());
