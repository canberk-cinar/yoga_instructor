/** The browser preview has the web app's own room. */
import { StateScreen } from "../components/StateScreen";
import { useT } from "../lib/auth";
import type { RoomKind } from "./token";

export function Room(_props: { kind: RoomKind; id: string; onLeave: () => void }) {
  const t = useT();
  return <StateScreen kind="empty" title={t.mobile.roomUnavailable} />;
}
