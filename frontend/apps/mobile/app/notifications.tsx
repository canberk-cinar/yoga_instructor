import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CategoryName } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Notice } from "../src/components/Form";
import { MenuList } from "../src/components/MenuList";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card, Chip, Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { useRefreshInbox, useWhen } from "../src/lib/inbox";
import { screenFor } from "../src/lib/links";
import { enablePush, type PushState, pushState } from "../src/lib/push";
import { categoryColors, useTheme } from "../src/theme";

type Kind = "advice" | "booking" | "wait" | "remind" | "coach" | "pay" | "group" | "consent" | "system";
type Filter = "all" | "unread" | "booking" | "advice" | "coach";

/** Notification type → the category colours the design gives it (system stays neutral). */
const TONE: Record<Kind, CategoryName | undefined> = {
  advice: "strength",
  booking: "cardio",
  wait: "live",
  remind: "yoga",
  coach: "health",
  pay: "nutrition",
  group: "live",
  consent: "dance",
  system: undefined,
};

/** Offers push once; nothing when it is on already or this build has none. */
function PushCard() {
  const t = useT();
  const [state, setState] = useState<PushState>("unavailable");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void pushState().then(setState);
  }, []);
  if (state === "on" || state === "unavailable") return null;
  const enable = async () => {
    setBusy(true);
    setError(null);
    try {
      setState(await enablePush());
    } catch (e) {
      setError(errorText(e, t.mobile.pushFailed));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <Text variant="h3">{t.mobile.pushTitle}</Text>
      <Text variant="label" tone="body">
        {state === "denied" ? t.mobile.pushDenied : t.mobile.pushBody}
      </Text>
      {error ? <Notice>{error}</Notice> : null}
      {state === "off" ? (
        <Button label={t.mobile.pushEnable} loading={busy} onPress={() => void enable()} />
      ) : null}
    </Card>
  );
}

/** MobileNotifications (InboxCenter). */
function Notifications() {
  const t = useT();
  const router = useRouter();
  const when = useWhen();
  const { c, scheme } = useTheme();
  const refresh = useRefreshInbox();
  const [filter, setFilter] = useState<Filter>("all");
  const [error, setError] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["notifications"],
    queryFn: () => unwrap(api.GET("/api/v1/notifications")),
  });
  const items = list.data ?? [];
  const unread = items.filter((n) => !n.read_at).length;
  const shown = items.filter((n) =>
    filter === "all" ? true : filter === "unread" ? !n.read_at : n.type === filter,
  );
  const filters: [Filter, string][] = [
    ["all", t.inbox.filterAll],
    ["unread", fill(t.inbox.filterUnread, { n: unread })],
    ["booking", t.inbox.filterBooking],
    ["advice", t.inbox.filterAdvice],
    ["coach", t.inbox.filterCoach],
  ];

  const run = async (call: () => Promise<unknown>) => {
    setError(null);
    try {
      await call();
      await refresh();
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };
  const read = (id: string) =>
    unwrap(
      api.POST("/api/v1/notifications/{notification_id}/read", {
        params: { path: { notification_id: id } },
      }),
    );

  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.inbox.title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <MenuList items={[{ label: t.inbox.tabMsgs, onPress: () => router.push("/messages") }]} />
        <PushCard />
        <View style={styles.chips}>
          {filters.map(([key, label]) => (
            <Chip key={key} label={label} selected={filter === key} onPress={() => setFilter(key)} />
          ))}
        </View>
        {error ? <Notice>{error}</Notice> : null}
        {list.isPending ? <StateScreen kind="loading" compact /> : null}
        {list.isError ? <StateScreen kind="error" compact onAction={() => void list.refetch()} /> : null}
        {list.data && !shown.length ? <StateScreen kind="empty" compact title={t.inbox.empty} /> : null}
        {unread ? (
          <Button
            label={t.inbox.markAll}
            variant="ghost"
            onPress={() => void run(() => unwrap(api.POST("/api/v1/notifications/read-all")))}
          />
        ) : null}
        {shown.map((n) => {
          const fresh = !n.read_at;
          const kind = n.type as Kind;
          const tone = TONE[kind] ? categoryColors(TONE[kind], scheme) : { bg: c.disabled, text: c.textBody };
          return (
            <Card key={n.notification_id}>
              <View style={styles.row}>
                <View
                  style={[styles.tag, { backgroundColor: tone.bg }]}
                  accessibilityElementsHidden
                  importantForAccessibility="no-hide-descendants"
                >
                  <Text variant="small" color={tone.text}>
                    {t.inbox[`tag_${kind}`]}
                  </Text>
                </View>
                <View style={styles.fill}>
                  <View style={styles.titleRow}>
                    {fresh ? <View style={[styles.dot, { backgroundColor: c.brand }]} /> : null}
                    <Text
                      variant="bodyStrong"
                      style={styles.fill}
                      accessibilityLabel={fresh ? `${n.title}, ${t.inbox.unreadLabel}` : n.title}
                    >
                      {n.title}
                    </Text>
                  </View>
                  <Text variant="label" tone="body">
                    {n.body}
                  </Text>
                  <Text variant="small" tone="secondary">
                    {when(n.created_at)}
                  </Text>
                </View>
              </View>
              {n.action && n.link ? (
                <Button
                  label={n.action}
                  variant="secondary"
                  onPress={() =>
                    void run(async () => {
                      if (fresh) await read(n.notification_id);
                      router.push(screenFor(n.link, n.title));
                    })
                  }
                />
              ) : fresh ? (
                <Button
                  label={t.inbox.markRead}
                  variant="ghost"
                  accessibilityHint={n.title}
                  onPress={() => void run(() => read(n.notification_id))}
                />
              ) : null}
            </Card>
          );
        })}
      </Screen>
    </Screen>
  );
}

export default function NotificationsScreen() {
  return (
    <RequireAccount>
      <Notifications />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  row: { flexDirection: "row", gap: 12 },
  titleRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  tag: { width: 40, height: 40, borderRadius: 12, alignItems: "center", justifyContent: "center" },
  dot: { width: 8, height: 8, borderRadius: 999 },
});
