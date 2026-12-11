import { useEffect } from "react";
import { Link, useRouteError } from "react-router";

import { ErrorState } from "../components/StateScreen/StateScreen";
import { useT } from "../lib/i18n";

/** Shown instead of React Router's developer error page when a screen fails to render.
 * The error goes to the console (no user data is sent anywhere). */
export function RouteError() {
  const t = useT();
  const error = useRouteError();
  useEffect(() => {
    console.error("Screen failed to render", error);
  }, [error]);
  return (
    <main
      id="main"
      style={{
        padding: "40px 16px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 16,
      }}
    >
      <ErrorState onRetry={() => window.location.reload()} />
      <Link to="/">{t.states.home}</Link>
    </main>
  );
}
