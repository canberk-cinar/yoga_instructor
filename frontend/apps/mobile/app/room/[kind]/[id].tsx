/** A live lesson room: a one-to-one booking or a group class. */
import { useLocalSearchParams, useRouter } from "expo-router";

import { Page } from "../../../src/components/Page";
import { RequireAccount } from "../../../src/components/RequireAccount";
import { useT } from "../../../src/lib/auth";
import { Room } from "../../../src/live/Room";

export default function RoomScreen() {
  const t = useT();
  const router = useRouter();
  const { kind, id } = useLocalSearchParams<{ kind: string; id: string }>();
  return (
    <RequireAccount>
      <Page title={t.live.roomTitle}>
        <Room
          kind={kind === "class" ? "class" : "booking"}
          id={id}
          onLeave={() => (router.canGoBack() ? router.back() : router.replace("/live"))}
        />
      </Page>
    </RequireAccount>
  );
}
