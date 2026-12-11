import { ApiError, type Schemas, unwrap } from "@forma/shared/api";
import { dativeTr, fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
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

import { Button } from "../components/Button";
import { CoachMark } from "../components/CoachMark";
import { Notice } from "../components/Form";
import { Icon } from "../components/Icon";
import { Markdown } from "../components/Markdown";
import { StateScreen } from "../components/StateScreen";
import { Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { coachColors, fontFor, radius, useTheme } from "../theme";
import { Feedback } from "./Feedback";

type Reply = Schemas["ChatResponse"];
type Msg =
  | { role: "user"; text: string; redacted?: boolean }
  | { role: "assistant"; text: string; kind?: string; turnId?: string | null; removed?: number };

const clock = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }) : "";

/** MobileChat (and MobileChatLimit when the daily quota is used up). Same API flow as the web chat. */
export function Chat() {
  const t = useT();
  const { c, scheme } = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { me } = useAuth();
  const { thread: urlThread = null } = useLocalSearchParams<{ thread?: string }>();
  // The thread on screen and the one whose stored history must be loaded differ when the thread was
  // started here: its messages are already on screen.
  const [threadId, setThreadId] = useState<string | null>(urlThread);
  const [toLoad, setToLoad] = useState<string | null>(urlThread);
  const [sent, setSent] = useState<Msg[]>([]);
  const [seenUrl, setSeenUrl] = useState(urlThread);
  if (urlThread !== seenUrl) {
    setSeenUrl(urlThread);
    if (urlThread !== threadId) {
      setThreadId(urlThread);
      setToLoad(urlThread);
      setSent([]);
    }
  }

  const slug = (me?.profile.coach ?? "lina") as CoachSlug;
  const cc = coachColors(slug, scheme);
  const coaches = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const coach = coaches.data?.find((x) => x.slug === slug);
  const name = coach?.name ?? slug[0]!.toUpperCase() + slug.slice(1);
  const quota = useQuery({ queryKey: ["quota"], queryFn: () => unwrap(api.GET("/api/v1/me/quota")) });
  const history = useQuery({
    queryKey: ["thread", toLoad],
    enabled: !!toLoad,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/chat/threads/{thread_id}/messages", { params: { path: { thread_id: toLoad! } } }),
      ),
  });

  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ status: number; text: string } | null>(null);
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);

  const stored: Msg[] =
    toLoad && history.data
      ? history.data.map((m) =>
          m.role === "user"
            ? { role: "user", text: m.content, redacted: m.redacted }
            : { role: "assistant", text: m.content },
        )
      : [];
  const messages = [...stored, ...sent];
  const limitReached = quota.data ? quota.data.remaining <= 0 : false;
  const disabled = error?.status === 503;
  const blocked = busy || limitReached || disabled;

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || blocked) return;
    setBusy(true);
    setError(null);
    setDraft("");
    setSent((m) => [...m, { role: "user", text: message }]);
    try {
      const r: Reply = await unwrap(
        api.POST("/api/v1/chat", {
          body: { message, coach: slug, ...(threadId ? { thread_id: threadId } : {}) },
        }),
      );
      // Kept in state only: changing the route param would re-create the tab screen and drop the
      // replies on screen (feedback ids, the user's unmasked lines).
      if (r.thread_id !== threadId) setThreadId(r.thread_id);
      // The user's line is shown as typed; the backend stored only the masked text.
      setSent((m) => [
        ...m,
        {
          role: "assistant",
          text: r.reply,
          kind: r.reply_kind,
          turnId: r.turn_id,
          removed: r.removed_claims.length,
        },
      ]);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["quota"] }),
        qc.invalidateQueries({ queryKey: ["threads", slug] }),
      ]);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      const detail = e instanceof ApiError && typeof e.detail === "string" ? e.detail : t.mobile.network;
      setError({ status, text: status === 409 ? t.chat.threadMismatch : detail });
      setSent((m) => m.slice(0, -1));
      setDraft(message);
      if (status === 429) await qc.invalidateQueries({ queryKey: ["quota"] });
    } finally {
      setBusy(false);
    }
  };

  const newChat = () => {
    setThreadId(null);
    setToLoad(null);
    setSent([]);
    setError(null);
    if (urlThread) router.setParams({ thread: undefined }); // opened from history: leave that thread
  };

  if (coaches.isPending) return <StateScreen kind="loading" />;

  return (
    <SafeAreaView edges={["top"]} style={[styles.fill, { backgroundColor: c.page }]}>
      <View style={[styles.header, { backgroundColor: c.card, borderBottomColor: c.line }]}>
        <CoachMark who={slug} size={40} />
        <View style={styles.fill}>
          <Text variant="h3" accessibilityRole="header">
            {name}
          </Text>
          <Text variant="label" tone="secondary" numberOfLines={1}>
            {fill(t.chat.subtitle, { focus: coach?.focus.tr ?? "" })}
          </Text>
        </View>
        <Pressable
          onPress={() => router.push("/chat-history")}
          accessibilityRole="button"
          accessibilityLabel={t.chat.history}
          style={[styles.headBtn, { borderColor: c.lineInput }]}
        >
          <Icon name="inbox" size={18} color={c.text} />
        </Pressable>
        <Pressable
          onPress={() => router.push("/coaches")}
          accessibilityRole="button"
          style={[styles.headBtn, styles.headText, { borderColor: c.lineInput }]}
        >
          <Text variant="label">{t.chat.change}</Text>
        </Pressable>
      </View>

      <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView
          ref={scroll}
          contentContainerStyle={styles.messages}
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}
          keyboardShouldPersistTaps="handled"
          accessibilityLiveRegion="polite"
        >
          {coach && !coach.ready ? <Notice>{fill(t.chat.notReady, { name })}</Notice> : null}
          {toLoad && history.isPending ? <StateScreen kind="loading" compact /> : null}
          {history.isError ? (
            <StateScreen kind="error" compact onAction={() => void history.refetch()} />
          ) : null}
          {messages.map((m, i) =>
            m.role === "user" ? (
              m.redacted ? (
                <Text key={i} variant="small" tone="secondary" style={styles.redacted}>
                  {t.chat.redacted}
                </Text>
              ) : (
                <View
                  key={i}
                  accessible
                  accessibilityLabel={`${t.chat.you}: ${m.text}`}
                  style={[styles.user, { backgroundColor: c.inverse }]}
                >
                  <Text color={c.onInverse}>{m.text}</Text>
                </View>
              )
            ) : (
              <Assistant key={i} msg={m} slug={slug} name={name} />
            ),
          )}
          {!messages.length && !busy && !threadId ? (
            <View style={styles.gap10}>
              <View style={[styles.ai, { backgroundColor: cc.bg }]}>
                <Text>{coach?.description.tr}</Text>
              </View>
              <View style={styles.wrap}>
                {(t.suggestions[slug] ?? "").split("|").map((q) => (
                  <Chip key={q} label={q} onPress={blocked ? undefined : () => void send(q)} />
                ))}
              </View>
            </View>
          ) : null}
          {busy ? (
            <Text variant="label" tone="secondary" accessibilityRole="text" accessibilityLiveRegion="polite">
              {fill(t.chat.sending, { name })}
            </Text>
          ) : null}
        </ScrollView>

        <View style={styles.compose}>
          <Pressable
            onPress={() => router.navigate("/live")}
            accessibilityRole="link"
            style={[styles.findTrainer, { borderColor: c.brandText }]}
          >
            <Text variant="label" tone="brand" style={styles.strong}>
              {t.mobile.findTrainer}
            </Text>
          </Pressable>
          {disabled ? (
            <StateScreen kind="error" compact title={t.chat.disabledTitle} body={t.chat.disabledBody} />
          ) : null}
          {limitReached && !disabled ? (
            <View style={[styles.limit, { backgroundColor: c.warningBg }]} accessibilityRole="alert">
              <Text variant="bodyStrong" color={c.warningText}>
                {t.chat.limitTitle}
              </Text>
              <Text variant="label" color={c.warningText}>
                {fill(t.chat.limitBody, { time: clock(quota.data?.resets_at) })}
              </Text>
              <Button
                label={t.chat.limitCta}
                onPress={() => router.push({ pathname: "/soon", params: { title: t.nav.premium } })}
              />
            </View>
          ) : null}
          {error && !disabled ? <Notice>{error.text}</Notice> : null}
          {quota.data ? (
            <View style={styles.gap4}>
              <View style={[styles.meter, { backgroundColor: c.line }]}>
                <View
                  style={[
                    styles.meterFill,
                    {
                      width: `${Math.min(100, (quota.data.used / Math.max(1, quota.data.limit)) * 100)}%`,
                      backgroundColor: limitReached ? c.warningText : c.brand,
                    },
                  ]}
                />
              </View>
              <Text variant="small" tone="secondary">
                {fill(t.chat.quota, { used: quota.data.used, limit: quota.data.limit })}
                {quota.data.resets_at
                  ? ` · ${fill(t.chat.quotaReset, { time: clock(quota.data.resets_at) })}`
                  : ""}
              </Text>
            </View>
          ) : null}
          <Text variant="small" tone="secondary">
            {fill(t.chat.disclaimer, { name })}
          </Text>
          <View style={styles.inputRow}>
            {threadId ? (
              <Pressable
                onPress={newChat}
                accessibilityRole="button"
                accessibilityLabel={t.chat.newChat}
                style={[styles.send, { backgroundColor: c.subtle }]}
              >
                <Text variant="h2">+</Text>
              </Pressable>
            ) : null}
            <TextInput
              accessibilityLabel={fill(t.chat.inputLabel, { to: dativeTr(name) })}
              placeholder={fill(t.chat.placeholder, { to: dativeTr(name) })}
              placeholderTextColor={c.lineMuted}
              value={draft}
              onChangeText={setDraft}
              maxLength={2000}
              editable={!blocked}
              onSubmitEditing={() => void send(draft)}
              returnKeyType="send"
              style={[
                styles.input,
                { color: c.text, backgroundColor: blocked ? c.disabled : c.card, borderColor: c.lineInput },
              ]}
            />
            <Pressable
              onPress={() => void send(draft)}
              disabled={!draft.trim() || blocked}
              accessibilityRole="button"
              accessibilityLabel={t.chat.send}
              accessibilityState={{ disabled: !draft.trim() || blocked }}
              style={[styles.send, { backgroundColor: !draft.trim() || blocked ? c.disabled : c.brand }]}
            >
              <Icon
                name="send"
                size={20}
                color={!draft.trim() || blocked ? c.textSecondary : "#FFFFFF"}
                strokeWidth={2}
              />
            </Pressable>
          </View>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function Assistant({
  msg,
  slug,
  name,
}: {
  msg: Extract<Msg, { role: "assistant" }>;
  slug: CoachSlug;
  name: string;
}) {
  const t = useT();
  const { c, scheme } = useTheme();
  const cc = coachColors(slug, scheme);
  // Reply styles: emergency (orange alert), referral / general mode (info), abstain (muted).
  const tone =
    msg.kind === "emergency"
      ? { bg: c.warningBg, fg: c.warningText, border: c.warningText }
      : msg.kind === "referral" || msg.kind === "general_mode"
        ? { bg: c.brandLight, fg: c.brandOnLight, border: c.brandLight }
        : msg.kind === "abstain" || msg.kind === "fallback"
          ? { bg: c.subtle, fg: c.textBody, border: c.subtle }
          : { bg: c.card, fg: c.text, border: c.line };
  return (
    <View style={styles.gap6}>
      <View style={styles.who}>
        <CoachMark who={slug} size={24} />
        <Text variant="small" color={cc.text}>
          {name}
        </Text>
      </View>
      <View
        // An emergency reply is read out as one alert.
        accessible={msg.kind === "emergency"}
        accessibilityRole={msg.kind === "emergency" ? "alert" : undefined}
        style={[styles.ai, { backgroundColor: tone.bg, borderColor: tone.border, borderWidth: 1 }]}
      >
        <Markdown text={msg.text} color={tone.fg} />
      </View>
      {msg.removed ? (
        <Text variant="small" tone="secondary">
          {fill(t.chat.removed, { n: msg.removed })}
        </Text>
      ) : null}
      {msg.turnId && msg.kind !== "emergency" ? <Feedback turnId={msg.turnId} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  strong: { fontFamily: fontFor[600] },
  gap4: { gap: 4 },
  gap6: { gap: 6 },
  gap10: { gap: 10 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  header: {
    minHeight: 72,
    paddingHorizontal: 16,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    borderBottomWidth: 1,
  },
  headBtn: {
    height: 40,
    minWidth: 40,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  headText: { paddingHorizontal: 12 },
  messages: { padding: 16, gap: 10, flexGrow: 1, justifyContent: "flex-end" },
  user: {
    alignSelf: "flex-end",
    maxWidth: "82%",
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: 18,
    borderBottomRightRadius: 4,
  },
  ai: {
    alignSelf: "flex-start",
    maxWidth: "88%",
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: 18,
    borderBottomLeftRadius: 4,
  },
  who: { flexDirection: "row", alignItems: "center", gap: 6 },
  redacted: { alignSelf: "flex-end", fontStyle: "italic" },
  compose: { paddingHorizontal: 16, paddingBottom: 12, paddingTop: 4, gap: 8 },
  findTrainer: {
    alignSelf: "flex-start",
    minHeight: 36,
    paddingHorizontal: 14,
    borderRadius: radius.chip,
    borderWidth: 1,
    justifyContent: "center",
  },
  limit: { padding: 14, borderRadius: radius.inner, gap: 6 },
  meter: { height: 6, borderRadius: 3, overflow: "hidden" },
  meterFill: { height: 6, borderRadius: 3 },
  inputRow: { flexDirection: "row", gap: 8, alignItems: "center" },
  input: {
    flex: 1,
    minWidth: 0, // let the field shrink so the send button always fits
    minHeight: 48,
    borderRadius: radius.input,
    borderWidth: 1,
    paddingHorizontal: 16,
    fontSize: 15,
    fontFamily: fontFor[400],
  },
  send: { width: 48, height: 48, borderRadius: radius.input, alignItems: "center", justifyContent: "center" },
});
