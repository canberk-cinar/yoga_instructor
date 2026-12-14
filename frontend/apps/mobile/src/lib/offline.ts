/**
 * What the app can still show without a connection: the account, today and the program.
 *
 * One JSON file in the app's private cache directory (not backed up). Contact details and pain areas
 * are left out, and the file is deleted whenever the session ends (see api.ts).
 */
import type { Me } from "@forma/shared/domain";
import { File, Paths } from "expo-file-system";
import { Platform } from "react-native";

import { localDay } from "./format";

export interface Saved {
  me: Me;
  program?: unknown;
  today?: unknown;
  /** The day `today` was fetched: yesterday's "today" is never shown. */
  todayOn?: string;
}

const file = () => new File(Paths.cache, "forma-offline.json");

export function loadOffline(): Saved | null {
  if (Platform.OS === "web") return null;
  try {
    const f = file();
    return f.exists ? (JSON.parse(f.textSync()) as Saved) : null;
  } catch {
    return null; // unreadable: as if there were none
  }
}

function write(saved: Saved) {
  if (Platform.OS === "web") return;
  try {
    const f = file();
    if (!f.exists) f.create();
    f.write(JSON.stringify(saved));
  } catch {
    // No space or no access: the app works, only not offline.
  }
}

/** Starts over when another account signs in. */
export function saveAccount(me: Me) {
  const prev = loadOffline();
  const same = prev?.me.user.user_id === me.user.user_id;
  write({
    ...(same ? prev : {}),
    me: {
      ...me,
      user: { ...me.user, email: "" },
      profile: { ...me.profile, phone: null, pain_areas: [] },
    },
  });
}

export function savePlan(part: { program: unknown } | { today: unknown }) {
  const prev = loadOffline();
  if (!prev) return;
  write({ ...prev, ...part, ...("today" in part ? { todayOn: localDay() } : {}) });
}

export function clearOffline() {
  if (Platform.OS === "web") return;
  try {
    const f = file();
    if (f.exists) f.delete();
  } catch {
    // The system clears its cache anyway.
  }
}

/** The cached answers, under the query keys the screens use. */
export function offlineQueries(saved: Saved): [string[], unknown][] {
  const out: [string[], unknown][] = [];
  if (saved.program !== undefined) out.push([["program"], saved.program]);
  if (saved.today !== undefined && saved.todayOn === localDay()) out.push([["today"], saved.today]);
  return out;
}
