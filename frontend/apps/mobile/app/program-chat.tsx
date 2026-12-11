import { type Schemas, unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { type ReactNode, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { CoachMark } from "../src/components/CoachMark";
import { LockedFeature, useFeature } from "../src/components/LockedFeature";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Chip, Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { coachName, useProgram } from "../src/lib/training";
import { radius, useTheme } from "../src/theme";

type Alt = Schemas["AlternativeOut"];
type Options = { sessionId: string; index: number; old: string; alts: Alt[] };
type Msg = { who: "user"; text: string } | { who: "coach"; text: string; options?: Options };

/** MobileProgramChat: swap a move by chat. No LLM: the coach offers the generator's suitable alternatives. */
function ProgramChat() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const allowed = useFeature("program_chat");
  const program = useProgram();
  const today = new Date().toISOString().slice(0, 10);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [busy, setBusy] = useState(false);

  const frame = (body: ReactNode) => (
    <Screen padded={false} scroll={false}>
      <Header title={t.training.editTitle} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>{body}</Screen>
    </Screen>
  );

  if (!allowed)
    return frame(
      <LockedFeature
        title={t.premium.lockedProgramChatTitle}
        body={t.premium.lockedProgramChatBody}
        perks={t.premium.lockedProgramChatPerks.split("|")}
      />,
    );
  if (program.isPending) return frame(<StateScreen kind="loading" compact />);
  if (program.isError)
    return frame(<StateScreen kind="error" compact onAction={() => void program.refetch()} />);
  const p = program.data;
  if (!p)
    return frame(
      <StateScreen kind="empty" compact title={t.training.noProgramTitle} body={t.training.noProgramBody} />,
    );

  const coach = p.coach as CoachSlug;
  const upcoming = p.sessions.filter((x) => x.scheduled_on >= today && !x.done);
  const session = upcoming.find((x) => x.session_id === sessionId) ?? upcoming[0];
  const day = (iso: string) =>
    new Date(iso).toLocaleDateString("tr-TR", { weekday: "short", day: "numeric", month: "short" });

  const ask = async (index: number, name: string) => {
    if (!session) return;
    setBusy(true);
    setMessages((m) => [...m, { who: "user", text: fill(t.training.whatInstead, { name }) }]);
    try {
      const alts = await unwrap(
        api.GET("/api/v1/program/sessions/{session_id}/alternatives", {
          params: { path: { session_id: session.session_id }, query: { index } },
        }),
      );
      setMessages((m) => [
        ...m,
        alts.length
          ? {
              who: "coach",
              text: fill(t.training.alternativesFor, { name }),
              options: { sessionId: session.session_id, index, old: name, alts },
            }
          : { who: "coach", text: t.training.noAlternatives },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { who: "coach", text: errorText(e, t.states.errorBody) }]);
    } finally {
      setBusy(false);
    }
  };

  const swap = async (o: Options, alt: Alt) => {
    setBusy(true);
    try {
      await unwrap(
        api.POST("/api/v1/program/sessions/{session_id}/swap", {
          params: { path: { session_id: o.sessionId } },
          body: { index: o.index, exercise: alt.exercise },
        }),
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["program"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]);
      setMessages((m) => [
        ...m,
        { who: "coach", text: fill(t.training.swapped, { old: o.old, new: alt.name }) },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { who: "coach", text: errorText(e, t.states.errorBody) }]);
    } finally {
      setBusy(false);
    }
  };

  const bubble = (text: string, key: number | string) => (
    <View key={key} style={[styles.ai, { backgroundColor: c.card, borderColor: c.line }]}>
      <Text>{text}</Text>
    </View>
  );

  return frame(
    <>
      <View style={styles.who}>
        <CoachMark who={coach} size={24} />
        <Text variant="small" tone="secondary">
          {coachName(coach)}
        </Text>
      </View>
      {bubble(t.training.editIntro, "intro")}
      <View accessibilityLiveRegion="polite" style={styles.gap10}>
        {messages.map((m, i) =>
          m.who === "user" ? (
            <View key={i} style={[styles.user, { backgroundColor: c.inverse }]}>
              <Text color={c.onInverse}>{m.text}</Text>
            </View>
          ) : (
            <View key={i} style={styles.gap10}>
              {bubble(m.text, `b${i}`)}
              {m.options?.alts.map((a) => (
                <View key={a.exercise} style={[styles.alt, { backgroundColor: c.card, borderColor: c.line }]}>
                  <Text variant="bodyStrong">{a.name}</Text>
                  {a.cues[0] ? (
                    <Text variant="label" tone="secondary">
                      {a.cues[0]}
                    </Text>
                  ) : null}
                  <Button
                    label={t.training.useThis}
                    variant="secondary"
                    disabled={busy}
                    onPress={() => void swap(m.options!, a)}
                  />
                </View>
              ))}
            </View>
          ),
        )}
      </View>
      <Text variant="label" tone="body">
        {t.training.pickSession}
      </Text>
      <View style={styles.wrap} accessibilityLabel={t.training.pickSession}>
        {upcoming.slice(0, 8).map((x) => (
          <Chip
            key={x.session_id}
            label={`${day(x.scheduled_on)} · ${x.title}`}
            selected={x.session_id === session?.session_id}
            onPress={() => setSessionId(x.session_id)}
          />
        ))}
      </View>
      {session ? (
        <View style={styles.wrap}>
          {session.items.map((it) => (
            <Chip
              key={`${session.session_id}-${it.index}`}
              label={fill(t.training.whatInstead, { name: it.name })}
              onPress={busy ? undefined : () => void ask(it.index, it.name)}
            />
          ))}
        </View>
      ) : null}
      <Text variant="small" tone="secondary">
        {t.training.painWarning}
      </Text>
    </>,
  );
}

export default function ProgramChatScreen() {
  return (
    <RequireAccount>
      <ProgramChat />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  gap10: { gap: 10 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  who: { flexDirection: "row", alignItems: "center", gap: 6 },
  ai: {
    alignSelf: "flex-start",
    maxWidth: "90%",
    padding: 12,
    borderRadius: 18,
    borderBottomLeftRadius: 4,
    borderWidth: 1,
  },
  user: { alignSelf: "flex-end", maxWidth: "82%", padding: 12, borderRadius: 18, borderBottomRightRadius: 4 },
  alt: { borderWidth: 1, borderRadius: radius.inner, padding: 12, gap: 6 },
});
