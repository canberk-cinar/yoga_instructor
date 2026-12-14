import { unwrap } from "@forma/shared/api";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { Pressable, StyleSheet, View } from "react-native";

import { CoachMark } from "../../src/components/CoachMark";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Header, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useAuth, useT } from "../../src/lib/auth";
import { useWhen } from "../../src/lib/inbox";
import { coachName } from "../../src/lib/training";
import { radius, useTheme } from "../../src/theme";

/** MobileMessages: conversations with trainers and the past chats with the AI coach. */
function Messages() {
  const t = useT();
  const router = useRouter();
  const when = useWhen();
  const { c } = useTheme();
  const { me } = useAuth();
  const slug = (me?.profile.coach ?? "lina") as CoachSlug;
  const people = useQuery({
    queryKey: ["conversations"],
    refetchInterval: 30_000,
    queryFn: () => unwrap(api.GET("/api/v1/conversations")),
  });
  const threads = useQuery({
    queryKey: ["threads", slug],
    queryFn: () => unwrap(api.GET("/api/v1/chat/threads", { params: { query: { coach: slug } } })),
  });
  const row = [styles.row, { backgroundColor: c.card, borderColor: c.line }];
  const empty = people.data?.length === 0 && threads.data?.length === 0;

  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.inbox.tabMsgs} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        {people.isPending || threads.isPending ? <StateScreen kind="loading" compact /> : null}
        {people.isError || threads.isError ? (
          <StateScreen
            kind="error"
            compact
            onAction={() => void Promise.all([people.refetch(), threads.refetch()])}
          />
        ) : null}
        {empty ? (
          <StateScreen
            kind="empty"
            compact
            title={t.inbox.msgsEmptyTitle}
            body={t.inbox.msgsEmptyBody}
            actionLabel={t.inbox.newChat}
            onAction={() => router.navigate("/coach")}
          />
        ) : null}
        {people.data?.map((p) => {
          const sub = p.last_body ?? (p.role === "member" ? t.trainer.trainerSub : t.trainer.studentSub);
          return (
            <Pressable
              key={p.conversation_id}
              onPress={() => router.push(`/messages/${p.conversation_id}`)}
              accessibilityRole="button"
              accessibilityLabel={`${p.other_name}, ${sub}${p.unread ? `, ${t.inbox.unreadLabel}` : ""}`}
              style={row}
            >
              <CoachMark who="human" size={40} initials={p.other_name.trim()[0]?.toLocaleUpperCase("tr")} />
              <View style={styles.fill}>
                <Text variant="bodyStrong">{p.other_name}</Text>
                <Text variant="small" tone="secondary" numberOfLines={1}>
                  {sub}
                </Text>
              </View>
              {p.last_message_at ? (
                <Text variant="small" tone="secondary">
                  {when(p.last_message_at)}
                </Text>
              ) : null}
              {p.unread ? <View style={[styles.dot, { backgroundColor: c.brand }]} /> : null}
            </Pressable>
          );
        })}
        {threads.data?.map((th) => (
          <Pressable
            key={th.thread_id}
            onPress={() => router.navigate({ pathname: "/coach", params: { thread: th.thread_id } })}
            accessibilityRole="button"
            accessibilityLabel={`${coachName(slug)}, ${t.inbox.coachSub}, ${when(th.last_seen_at)}`}
            style={row}
          >
            <CoachMark who={slug} size={40} />
            <View style={styles.fill}>
              <Text variant="bodyStrong">{coachName(slug)}</Text>
              <Text variant="small" tone="secondary">
                {t.inbox.coachSub}
              </Text>
            </View>
            <Text variant="small" tone="secondary">
              {when(th.last_seen_at)}
            </Text>
          </Pressable>
        ))}
      </Screen>
    </Screen>
  );
}

export default function MessagesScreen() {
  return (
    <RequireAccount>
      <Messages />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 14,
    borderRadius: radius.inner,
    borderWidth: 1,
  },
  dot: { width: 9, height: 9, borderRadius: 999 },
});
