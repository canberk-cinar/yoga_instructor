import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { type ComponentRef, useRef, useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Notice } from "../../src/components/Form";
import { Icon } from "../../src/components/Icon";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Header } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useLocale, useT } from "../../src/lib/auth";
import { fontFor, radius, useTheme } from "../../src/theme";

/** A conversation between a member and a trainer. New messages are fetched every 15 seconds. */
function Thread({ id }: { id: string }) {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const locale = useLocale();
  const { c } = useTheme();
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const people = useQuery({
    queryKey: ["conversations"],
    queryFn: () => unwrap(api.GET("/api/v1/conversations")),
  });
  const messages = useQuery({
    queryKey: ["messages", id],
    refetchInterval: 15_000,
    queryFn: async () => {
      const path = { conversation_id: id };
      const rows = await unwrap(
        api.GET("/api/v1/conversations/{conversation_id}/messages", { params: { path } }),
      );
      await api.POST("/api/v1/conversations/{conversation_id}/read", { params: { path } });
      void qc.invalidateQueries({ queryKey: ["unread"] });
      void qc.invalidateQueries({ queryKey: ["conversations"] });
      return rows;
    },
  });
  const person = people.data?.find((p) => p.conversation_id === id);
  const title = person?.other_name ?? t.inbox.tabMsgs;

  const send = async () => {
    const body = draft.trim();
    if (!body) return;
    setSending(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/conversations/{conversation_id}/messages", {
          params: { path: { conversation_id: id } },
          body: { body },
        }),
      );
      setDraft("");
      await qc.invalidateQueries({ queryKey: ["messages", id] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setSending(false);
    }
  };
  const off = !draft.trim() || sending;

  return (
    <SafeAreaView edges={["top", "bottom"]} style={[styles.fill, { backgroundColor: c.page }]}>
      <Header title={title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView
          ref={scroll}
          contentContainerStyle={styles.messages}
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}
          keyboardShouldPersistTaps="handled"
          accessibilityLiveRegion="polite"
        >
          {messages.isPending ? <StateScreen kind="loading" compact /> : null}
          {messages.isError ? (
            <StateScreen kind="error" compact onAction={() => void messages.refetch()} />
          ) : null}
          {messages.data && !messages.data.length ? (
            <Text tone="secondary">{t.trainer.threadEmpty}</Text>
          ) : null}
          {messages.data?.map((m) => {
            const time = new Date(m.created_at).toLocaleTimeString(locale, {
              hour: "2-digit",
              minute: "2-digit",
            });
            return (
              <View
                key={m.message_id}
                accessible
                accessibilityLabel={`${m.mine ? t.chat.you : title}: ${m.body}, ${time}`}
                style={[styles.message, m.mine ? styles.mine : styles.theirs]}
              >
                <View style={[styles.bubble, { backgroundColor: m.mine ? c.brand : c.card }]}>
                  <Text color={m.mine ? "#FFFFFF" : c.text}>{m.body}</Text>
                </View>
                <Text variant="small" tone="secondary">
                  {time}
                </Text>
              </View>
            );
          })}
        </ScrollView>
        <View style={[styles.composer, { backgroundColor: c.card, borderTopColor: c.line }]}>
          {error ? <Notice>{error}</Notice> : null}
          <View style={styles.row}>
            <TextInput
              accessibilityLabel={t.trainer.compose}
              placeholder={t.trainer.compose}
              placeholderTextColor={c.lineMuted}
              value={draft}
              onChangeText={setDraft}
              maxLength={2000}
              multiline
              style={[styles.input, { color: c.text, backgroundColor: c.card, borderColor: c.lineInput }]}
            />
            <Pressable
              onPress={() => void send()}
              disabled={off}
              accessibilityRole="button"
              accessibilityLabel={t.trainer.send}
              accessibilityState={{ disabled: off }}
              style={[styles.send, { backgroundColor: off ? c.disabled : c.brand }]}
            >
              <Icon name="send" size={20} color={off ? c.textSecondary : "#FFFFFF"} strokeWidth={2} />
            </Pressable>
          </View>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

export default function Conversation() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <RequireAccount>
      <Thread id={id} />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  messages: { padding: 20, gap: 10 },
  message: { maxWidth: "80%", gap: 2 },
  mine: { alignSelf: "flex-end", alignItems: "flex-end" },
  theirs: { alignSelf: "flex-start", alignItems: "flex-start" },
  bubble: { paddingHorizontal: 14, paddingVertical: 10, borderRadius: radius.inner },
  composer: { padding: 12, gap: 8, borderTopWidth: 1 },
  row: { flexDirection: "row", alignItems: "flex-end", gap: 8 },
  input: {
    flex: 1,
    minWidth: 0,
    minHeight: 48,
    maxHeight: 120,
    borderRadius: radius.input,
    borderWidth: 1,
    paddingHorizontal: 16,
    paddingVertical: 12,
    fontSize: 15,
    fontFamily: fontFor[400],
  },
  send: { width: 48, height: 48, borderRadius: radius.input, alignItems: "center", justifyContent: "center" },
});
