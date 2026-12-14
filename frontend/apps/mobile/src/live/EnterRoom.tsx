/** The way into a room: a button while it is open, otherwise when it opens. */
import { useRouter } from "expo-router";

import { Button } from "../components/Button";
import { Text } from "../components/Text";
import { useT } from "../lib/auth";

export function EnterRoom({ kind, id, open }: { kind: "booking" | "class"; id: string; open: boolean }) {
  const t = useT();
  const router = useRouter();
  return open ? (
    <Button label={t.live.enter} onPress={() => router.push(`/room/${kind}/${id}`)} />
  ) : (
    <Text variant="small" tone="secondary">
      {t.live.roomSoon}
    </Text>
  );
}
