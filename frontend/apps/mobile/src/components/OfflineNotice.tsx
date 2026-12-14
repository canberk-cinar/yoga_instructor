/** Shown on the screens that can work from the saved copy. */
import { useAuth, useT } from "../lib/auth";
import { Button } from "./Button";
import { Notice } from "./Form";

export function OfflineNotice() {
  const t = useT();
  const { offline, reconnect } = useAuth();
  if (!offline) return null;
  return (
    <>
      <Notice>{t.states.offline}</Notice>
      <Button label={t.states.reconnect} variant="secondary" onPress={() => void reconnect()} />
    </>
  );
}
