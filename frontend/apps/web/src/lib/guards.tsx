import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { LoadingState } from "../components/StateScreen/StateScreen";
import { gateFor, useAuth } from "./auth";

function Splash() {
  return (
    <main id="main" style={{ maxWidth: 560, margin: "15vh auto", padding: 16 }}>
      <LoadingState />
    </main>
  );
}

/** App screens: signed in, e-mail verified, onboarding done. */
export function RequireAccount({ children }: { children: ReactNode }) {
  const { status, me } = useAuth();
  const location = useLocation();
  if (status === "loading") return <Splash />;
  if (status === "anonymous" || !me) {
    const next = location.pathname + location.search;
    return <Navigate to={next === "/" ? "/login" : `/login?next=${encodeURIComponent(next)}`} replace />;
  }
  const gate = gateFor(me);
  return gate ? <Navigate to={gate} replace /> : <>{children}</>;
}

/** A step of the sign-up funnel: signed in, and this is the step the account is at. */
export function RequireStep({
  step,
  children,
}: {
  step: "/verify-email" | "/onboarding";
  children: ReactNode;
}) {
  const { status, me } = useAuth();
  if (status === "loading") return <Splash />;
  if (status === "anonymous" || !me) return <Navigate to="/login" replace />;
  const gate = gateFor(me);
  if (gate === step) return <>{children}</>;
  return <Navigate to={gate ?? "/"} replace />;
}

/** Login / sign-up / password pages: signed-in accounts go on. */
export function PublicOnly({ children }: { children: ReactNode }) {
  const { status, me } = useAuth();
  if (status === "loading") return <Splash />;
  if (status === "ready" && me) return <Navigate to={gateFor(me) ?? "/"} replace />;
  return <>{children}</>;
}
