/** MobileTrainerAI: the rule-based lesson assistant (analysis, move ideas, a draft plan). */
import { unwrap } from "@forma/shared/api";
import { ASSISTANT_STARTERS, errorText, type Lesson } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { category } from "@forma/shared/tokens";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useRef, useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  type ScrollViewInstance,
  StyleSheet,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Notice } from "../src/components/Form";
import { RequireAccount } from "../src/components/RequireAccount";
import { Card, Chip, Header } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { useMyLessons } from "../src/studio/lessons";
import { radius, useTheme } from "../src/theme";

type Idea = { area: string; name: string; dose: string };
type Turn = {
  who: "me" | "ai";
  text: string;
  coverage?: Record<string, number>;
  ideas?: Idea[];
  plan?: Lesson | null;
  chips?: string[];
};

function Assistant() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const scroll = useRef<ScrollViewInstance>(null);
  const lessons = useMyLessons().data ?? [];
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [target, setTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const fail = (e: unknown) => setError(errorText(e, t.states.errorBody));
  const ask = useMutation({
    mutationFn: (message: string) => unwrap(api.POST("/api/v1/trainer/assistant", { body: { message } })),
    onSuccess: (r) =>
      setTurns((ts) => [
        ...ts,
        {
          who: "ai",
          text: r.text,
          coverage: r.intent === "analyze" ? r.coverage : undefined,
          ideas: r.suggestions as Idea[],
          plan: r.plan as unknown as Lesson | null,
          chips: r.chips,
        },
      ]),
    onError: fail,
  });

  function send(text: string) {
    const msg = text.trim();
    if (!msg || ask.isPending) return;
    setError(null);
    setNote(null);
    setTurns((ts) => [...ts, { who: "me", text: msg }]);
    setDraft("");
    ask.mutate(msg);
  }

  /** Adds a suggested move to the chosen lesson's main (second) block. */
  async function addIdea(m: Idea) {
    const lesson = lessons.find((l) => l.lesson_id === target);
    if (!lesson) return;
    const main = Math.min(1, lesson.blocks.length - 1);
    const blocks = lesson.blocks.map((b, i) =>
      i === main ? { ...b, moves: [...b.moves, { name: m.name, dose: m.dose }] } : b,
    );
    setError(null);
    try {
      await unwrap(
        api.PATCH("/api/v1/trainer/lessons/{lesson_id}", {
          params: { path: { lesson_id: lesson.lesson_id } },
          body: { blocks },
        }),
      );
      setNote(`${t.studio.added}: ${m.name}`);
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
      await qc.invalidateQueries({ queryKey: ["lesson", lesson.lesson_id] });
    } catch (e) {
      fail(e);
    }
  }

  async function savePlan(p: Lesson) {
    setError(null);
    try {
      const saved = await unwrap(
        api.POST("/api/v1/trainer/lessons", {
          body: {
            title: p.title,
            branch: p.branch,
            variant: p.variant,
            level: p.level as "all",
            minutes: p.minutes,
            place: p.place as "both",
            blurb: p.blurb,
            blocks: p.blocks,
          },
        }),
      );
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
      router.push(`/lessons/${saved.lesson_id}`);
    } catch (e) {
      fail(e);
    }
  }

  const chips = turns.at(-1)?.chips ?? ASSISTANT_STARTERS;
  return (
    <SafeAreaView edges={["top", "bottom"]} style={[styles.fill, { backgroundColor: c.page }]}>
      <Header title={t.studio.assistTitle} onBack={() => router.back()} backLabel={t.mobile.back} />
      <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <ScrollView
          ref={scroll}
          contentContainerStyle={styles.body}
          keyboardShouldPersistTaps="handled"
          onContentSizeChange={() => {
            if (turns.length) scroll.current?.scrollToEnd({ animated: true });
          }}
        >
          <Text variant="label" tone="secondary">
            {t.studio.assistLead} {t.studio.assistNote}
          </Text>
          {turns.map((x, i) => (
            <View key={i} style={styles.turn}>
              <View
                style={[
                  styles.bubble,
                  x.who === "me"
                    ? { alignSelf: "flex-end", backgroundColor: c.text }
                    : { alignSelf: "flex-start", backgroundColor: c.subtle },
                ]}
              >
                <Text color={x.who === "me" ? c.card : c.text}>{x.text}</Text>
              </View>
              {x.coverage ? (
                <Card>
                  <Text variant="bodyStrong">{t.studio.coverage}</Text>
                  {Object.entries(x.coverage).map(([area, pct]) => (
                    <View key={area} accessible accessibilityLabel={`${area}: %${pct}`} style={styles.cover}>
                      <Text variant="small" style={styles.area}>
                        {area}
                      </Text>
                      <View style={[styles.track, { backgroundColor: c.line }]}>
                        <View
                          style={{
                            height: "100%",
                            width: `${pct}%`,
                            borderRadius: 4,
                            backgroundColor: pct < 34 ? category.strength.accent : c.brand,
                          }}
                        />
                      </View>
                      <Text variant="small" style={styles.pct}>
                        %{pct}
                      </Text>
                    </View>
                  ))}
                </Card>
              ) : null}
              {x.ideas?.map((m) => (
                <Card key={m.name}>
                  <Text variant="bodyStrong">
                    {m.name} · {m.dose}
                  </Text>
                  <Text variant="small" tone="secondary">
                    {m.area}
                  </Text>
                  <Button
                    label={t.studio.addToLesson}
                    a11yLabel={`${t.studio.addToLesson}: ${m.name}`}
                    variant="secondary"
                    disabled={!target}
                    onPress={() => void addIdea(m)}
                  />
                </Card>
              ))}
              {x.plan ? (
                <Card>
                  <Text variant="h3">
                    {x.plan.title} · {fill(t.studio.minutes, { n: x.plan.minutes })}
                  </Text>
                  {x.plan.blocks.map((b, j) => (
                    <Text key={j} variant="label">
                      {b.name} ({fill(t.studio.minutes, { n: b.minutes })}):{" "}
                      {b.moves.map((m) => m.name).join(", ")}
                    </Text>
                  ))}
                  <Button label={t.studio.saveAsLesson} onPress={() => void savePlan(x.plan!)} />
                </Card>
              ) : null}
            </View>
          ))}
          {turns.some((x) => x.ideas?.length) ? (
            <View style={styles.turn}>
              <Text variant="label">{lessons.length ? t.studio.pickLesson : t.studio.noLesson}</Text>
              <View style={styles.wrap}>
                {lessons.map((l) => (
                  <Chip
                    key={l.lesson_id}
                    label={l.title}
                    selected={target === l.lesson_id}
                    onPress={() => setTarget(l.lesson_id)}
                  />
                ))}
              </View>
            </View>
          ) : null}
          <View style={styles.wrap}>
            {chips.map((x) => (
              <Chip key={x} label={x} onPress={() => send(x)} />
            ))}
          </View>
          {error ? <Notice>{error}</Notice> : null}
          {note ? <Notice tone="ok">{note}</Notice> : null}
        </ScrollView>
        <View style={[styles.composer, { backgroundColor: c.card, borderTopColor: c.line }]}>
          <View style={styles.fill}>
            <Field
              label={t.studio.ask}
              value={draft}
              maxLength={500}
              onChangeText={setDraft}
              onSubmitEditing={() => send(draft)}
              returnKeyType="send"
            />
          </View>
          <Button
            label={t.studio.send}
            loading={ask.isPending}
            disabled={!draft.trim()}
            onPress={() => send(draft)}
          />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

export default function AssistantScreen() {
  return (
    <RequireAccount>
      <Assistant />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  body: { padding: 20, gap: 14 },
  turn: { gap: 8 },
  bubble: { maxWidth: "85%", padding: 12, borderRadius: radius.inner },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  cover: { flexDirection: "row", alignItems: "center", gap: 8 },
  area: { width: 110 },
  track: { flex: 1, height: 8, borderRadius: 999, overflow: "hidden" },
  pct: { width: 40, textAlign: "right" },
  composer: { flexDirection: "row", alignItems: "flex-end", gap: 8, padding: 12, borderTopWidth: 1 },
});
