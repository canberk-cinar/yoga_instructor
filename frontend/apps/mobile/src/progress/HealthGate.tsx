import { useRouter } from "expo-router";
import type { ReactNode } from "react";

import { StateScreen } from "../components/StateScreen";
import { useAuth, useT } from "../lib/auth";

/** Weight, measurements and photos are health data: without the consent nothing is asked for. */
export function HealthGate({ children }: { children: ReactNode }) {
  const t = useT();
  const router = useRouter();
  const { me } = useAuth();
  if (me?.health_processing_allowed) return <>{children}</>;
  return (
    <StateScreen
      kind="denied"
      compact
      title={t.progress.consentTitle}
      body={t.progress.consentBody}
      actionLabel={t.progress.toPrivacy}
      onAction={() => router.push("/settings/privacy")}
    />
  );
}
