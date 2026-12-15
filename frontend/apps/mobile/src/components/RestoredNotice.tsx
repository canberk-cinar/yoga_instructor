/** One-time note after a sign-in that restored an account waiting for deletion. */
import { useAuth, useT } from "../lib/auth";
import { Button } from "./Button";
import { Notice } from "./Form";

export function RestoredNotice() {
  const t = useT();
  const { restored, dismissRestored } = useAuth();
  if (!restored) return null;
  return (
    <>
      <Notice tone="ok">{t.auth.restored}</Notice>
      <Button label={t.auth.ok} variant="secondary" onPress={dismissRestored} />
    </>
  );
}
