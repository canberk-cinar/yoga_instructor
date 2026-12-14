/** MobileTrainerAnim: describe a move, watch the stick figure, narrate it and keep it. */
import { unwrap } from "@forma/shared/api";
import { ANIMATION_STARTERS, errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { matchMove, type Move, MOVES, parseCommand } from "@forma/shared/poses";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as Speech from "expo-speech";
import { useCallback, useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Checkbox, Notice, Segmented } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { Card, Chip } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { AnimatedFigure } from "../src/studio/AnimatedFigure";
import { useMyLessons } from "../src/studio/lessons";
import { radius, useTheme } from "../src/theme";

type Speed = "slow" | "normal" | "fast";
type Look = "line" | "color" | "outline";

function Studio() {
  const t = useT();
  const { c } = useTheme();
  const qc = useQueryClient();
  const lessons = useMyLessons().data ?? [];
  const saved = useQuery({
    queryKey: ["animations"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/animations")),
  });
  const [move, setMove] = useState<Move>(MOVES[0]!);
  const [speed, setSpeed] = useState<Speed>("normal");
  const [look, setLook] = useState<Look>("line");
  const [mirror, setMirror] = useState(false);
  const [narration, setNarration] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [step, setStep] = useState(0);
  const [reply, setReply] = useState(t.studio.animHello);
  const [draft, setDraft] = useState("");
  const [lessonId, setLessonId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const spoken = useRef({ narration, move });
  useEffect(() => {
    spoken.current = { narration, move };
    if (!narration || !playing) void Speech.stop();
  }, [narration, move, playing]);
  useEffect(() => () => void Speech.stop(), []);

  const onStep = useCallback((i: number) => {
    setStep(i);
    const { narration: on, move: m } = spoken.current;
    if (!on) return;
    void Speech.stop();
    Speech.speak(m.steps[i] ?? "", { language: "tr-TR" });
  }, []);

  function send(text: string) {
    const msg = text.trim();
    if (!msg) return;
    const found = matchMove(msg);
    const cmd = parseCommand(msg);
    if (found) {
      setMove(found);
      setStep(0);
      setReply(fill(t.studio.animReady, { name: found.name }));
    } else if (Object.keys(cmd).length) {
      setReply(t.studio.animChanged);
    } else {
      setReply(fill(t.studio.animUnknown, { list: MOVES.map((m) => m.name).join(", ") }));
    }
    if (cmd.speed) setSpeed(cmd.speed);
    if (cmd.style) setLook(cmd.style);
    if (cmd.mirror !== undefined) setMirror((m) => !m);
    if (cmd.narration !== undefined) setNarration(cmd.narration);
    setDraft("");
  }

  async function save() {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/animations", {
          body: {
            move: move.key,
            title: move.name,
            speed,
            style: look,
            mirror,
            narration,
            lesson_id: lessonId,
          },
        }),
      );
      setNote(t.studio.animSaved);
      await qc.invalidateQueries({ queryKey: ["animations"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title={t.studio.tabAnim}>
      <Card>
        <Text variant="h3">
          {t.studio.preview} · {move.name}
        </Text>
        <Text variant="small" tone="secondary">
          {move.category}
        </Text>
        <View style={[styles.stage, { backgroundColor: c.subtle }]}>
          <AnimatedFigure
            move={move}
            speed={speed}
            look={look}
            mirror={mirror}
            playing={playing}
            label={`${move.name} · ${move.steps[step] ?? ""}`}
            onStep={onStep}
          />
        </View>
        <Text variant="label" accessibilityLiveRegion="polite">
          {fill(t.studio.step, { n: step + 1, total: move.poses.length })} · {move.steps[step]}
        </Text>
        <Button
          label={playing ? t.studio.pause : t.studio.play}
          variant="secondary"
          onPress={() => setPlaying((p) => !p)}
        />
        <Segmented
          label={t.studio.speed}
          value={speed}
          onChange={setSpeed}
          options={[
            ["slow", t.studio.speed_slow],
            ["normal", t.studio.speed_normal],
            ["fast", t.studio.speed_fast],
          ]}
        />
        <Segmented
          label={t.studio.style}
          value={look}
          onChange={setLook}
          options={[
            ["line", t.studio.style_line],
            ["color", t.studio.style_color],
            ["outline", t.studio.style_outline],
          ]}
        />
        <Checkbox checked={mirror} onChange={setMirror}>
          {t.studio.mirror}
        </Checkbox>
        <Checkbox checked={narration} onChange={setNarration}>
          {t.studio.narration}
        </Checkbox>
      </Card>

      <Card>
        <Text accessibilityLiveRegion="polite">{reply}</Text>
        <View style={styles.wrap}>
          {ANIMATION_STARTERS.map((x) => (
            <Chip key={x} label={x} onPress={() => send(x)} />
          ))}
        </View>
        <Field
          label={t.studio.describe}
          value={draft}
          maxLength={200}
          onChangeText={setDraft}
          onSubmitEditing={() => send(draft)}
          returnKeyType="send"
        />
        <Button
          label={t.studio.send}
          variant="secondary"
          disabled={!draft.trim()}
          onPress={() => send(draft)}
        />
      </Card>

      <Card>
        {lessons.length ? (
          <>
            <Text variant="label">{t.studio.pickLesson}</Text>
            <View style={styles.wrap}>
              {lessons.map((l) => (
                <Chip
                  key={l.lesson_id}
                  label={l.title}
                  selected={lessonId === l.lesson_id}
                  onPress={() => setLessonId(lessonId === l.lesson_id ? null : l.lesson_id)}
                />
              ))}
            </View>
          </>
        ) : null}
        {error ? <Notice>{error}</Notice> : null}
        {note ? <Notice tone="ok">{note}</Notice> : null}
        <Button label={t.studio.saveAnim} loading={busy} onPress={() => void save()} />
        <Text variant="small" tone="secondary">
          {t.studio.safetyNote}
        </Text>
      </Card>

      <Card>
        <Text variant="h3">{t.studio.myAnims}</Text>
        {!saved.data?.length ? <Text tone="secondary">{t.studio.noAnims}</Text> : null}
        {saved.data?.map((a) => (
          <Button
            key={a.animation_id}
            variant="ghost"
            label={`${a.title} · ${t.studio[`speed_${a.speed as Speed}`]} · ${t.studio[`style_${a.style as Look}`]}`}
            onPress={() => {
              const m = MOVES.find((x) => x.key === a.move);
              if (!m) return;
              setMove(m);
              setStep(0);
              setSpeed(a.speed as Speed);
              setLook(a.style as Look);
              setMirror(a.mirror);
            }}
          />
        ))}
      </Card>
    </Page>
  );
}

export default function AnimationsScreen() {
  return (
    <RequireAccount>
      <Studio />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  stage: { borderRadius: radius.inner, padding: 12 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});
