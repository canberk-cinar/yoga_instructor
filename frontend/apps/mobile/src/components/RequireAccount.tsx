import { Redirect } from "expo-router";
import type { ReactNode } from "react";

import { useAuth } from "../lib/auth";
import { StateScreen } from "./StateScreen";

/** Screens outside the tab groups (profile, settings) opened by a link: signed-out phones go to welcome. */
export function RequireAccount({ children }: { children: ReactNode }) {
  const { status, me } = useAuth();
  if (status === "anonymous") return <Redirect href="/welcome" />;
  if (!me) return <StateScreen kind="loading" />;
  return children;
}
