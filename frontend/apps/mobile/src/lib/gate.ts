import { accountGate } from "@forma/shared/domain";
import { useSegments } from "expo-router";

import { type Mode, useAuth } from "./auth";

/**
 * Where a tab group must send the user instead of rendering, or null.
 *
 * Only while the group is the visible route: the tab groups stay mounted under pushed screens
 * (profile, mode switch), and redirecting from there would yank the user away mid-flow.
 */
export function useTabGate(group: "(tabs)" | "trainer", wants: Mode) {
  const { status, me, mode } = useAuth();
  const segments = useSegments();
  if (segments[0] !== group) return null;
  if (status === "anonymous" || !me) return status === "anonymous" ? "/welcome" : null;
  const gate = accountGate(me);
  if (gate) return gate;
  if (mode !== wants) return wants === "trainer" ? "/" : "/trainer";
  return null;
}
