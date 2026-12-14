/** A lesson's plan: a library lesson can be converted, an own lesson edited or deleted. */
import { unwrap } from "@forma/shared/api";
import { errorText, type Lesson } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { Field } from "../../src/components/Field";
import { Notice } from "../../src/components/Form";
import { Icon } from "../../src/components/Icon";
import { Page } from "../../src/components/Page";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Card } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";
import { confirm } from "../../src/lib/confirm";
import { useTheme } from "../../src/theme";

type Move = Lesson["blocks"][number]["moves"][number];

function Detail() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { lessonId } = useLocalSearchParams<{ lessonId: string }>();
  const q = useQuery({
    queryKey: ["lesson", lessonId],
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/lessons/{lesson_id}", { params: { path: { lesson_id: lessonId } } }),
      )) as unknown as Lesson,
  });
  const [draft, setDraft] = useState<Lesson | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const l = draft ?? q.data;
  if (!l)
    return (
      <Page title={t.studio.libTitle}>
        <StateScreen kind={q.isError ? "error" : "loading"} onAction={() => void q.refetch()} />
      </Page>
    );
  const editing = draft !== null;
  const setBlocks = (blocks: Lesson["blocks"]) => setDraft({ ...l, blocks });
  const path = { params: { path: { lesson_id: l.lesson_id } } };

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await fn();
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }
  const convert = () =>
    run(async () => {
      const copy = await unwrap(api.POST("/api/v1/lessons/{lesson_id}/copy", path));
      router.replace(`/lessons/${copy.lesson_id}`);
    });
  const save = () =>
    run(async () => {
      const saved = await unwrap(
        api.PATCH("/api/v1/trainer/lessons/{lesson_id}", {
          ...path,
          body: { title: l.title, blocks: l.blocks },
        }),
      );
      qc.setQueryData(["lesson", lessonId], saved);
      setDraft(null);
      setNote(t.studio.saved);
    });
  const remove = async () => {
    if (!(await confirm(fill(t.mobile.deleteEntry, { what: l.title }), t.studio.delete, t.settings.cancel)))
      return;
    await run(async () => {
      await unwrap(api.DELETE("/api/v1/trainer/lessons/{lesson_id}", path));
      router.back();
    });
  };

  return (
    <Page title={editing ? t.studio.edit : l.title}>
      <Text variant="label" tone="secondary">
        {[
          t.studio[`level_${l.level as "all"}`],
          fill(t.studio.minutes, { n: l.minutes }),
          t.studio[`place_${l.place as "both"}`],
          l.library ? (l.status === "approved" ? t.studio.approved : t.studio.draft) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </Text>
      {editing ? (
        <Field
          label={t.studio.titleLabel}
          value={l.title}
          maxLength={120}
          onChangeText={(title) => setDraft({ ...l, title })}
        />
      ) : l.blurb ? (
        <Text tone="secondary">{l.blurb}</Text>
      ) : null}
      {l.notice ? <Notice>{t.studio.notice}</Notice> : null}
      {l.blocks.map((b, bi) => (
        <Card key={bi}>
          <Text variant="h3">
            {b.name} · {fill(t.studio.minutes, { n: b.minutes })}
          </Text>
          {b.moves.map((m, mi) => (
            <View key={mi} style={[styles.move, { borderTopColor: c.line }]}>
              <Text style={styles.fill}>{m.name}</Text>
              <Text variant="label" tone="secondary">
                {m.dose}
              </Text>
              {editing ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={`${t.studio.removeMove}: ${m.name}`}
                  style={styles.remove}
                  onPress={() =>
                    setBlocks(
                      l.blocks.map((x, i) =>
                        i === bi ? { ...x, moves: x.moves.filter((_, j) => j !== mi) } : x,
                      ),
                    )
                  }
                >
                  <Icon name="x" size={18} color={c.textSecondary} />
                </Pressable>
              ) : null}
            </View>
          ))}
          {editing ? (
            <AddMove
              block={b.name}
              onAdd={(m) =>
                setBlocks(l.blocks.map((x, i) => (i === bi ? { ...x, moves: [...x.moves, m] } : x)))
              }
            />
          ) : null}
        </Card>
      ))}
      {error ? <Notice>{error}</Notice> : null}
      {note ? <Notice tone="ok">{note}</Notice> : null}
      {l.library ? <Button label={t.studio.convert} loading={busy} onPress={() => void convert()} /> : null}
      {l.owned && editing ? (
        <Button label={t.studio.save} loading={busy} onPress={() => void save()} />
      ) : null}
      {l.owned && !editing ? (
        <Button label={t.studio.edit} variant="secondary" onPress={() => setDraft(l)} />
      ) : null}
      {l.owned ? (
        <Button label={t.studio.delete} variant="ghost" disabled={busy} onPress={() => void remove()} />
      ) : null}
    </Page>
  );
}

function AddMove({ block, onAdd }: { block: string; onAdd: (m: Move) => void }) {
  const t = useT();
  const [name, setName] = useState("");
  const [dose, setDose] = useState("");
  return (
    <View style={styles.add}>
      <Field
        label={t.studio.moveName}
        accessibilityLabel={`${t.studio.moveName} (${block})`}
        value={name}
        maxLength={80}
        onChangeText={setName}
      />
      <Field
        label={t.studio.dose}
        accessibilityLabel={`${t.studio.dose} (${block})`}
        value={dose}
        maxLength={40}
        onChangeText={setDose}
      />
      <Button
        label={t.studio.addMove}
        a11yLabel={`${t.studio.addMove}: ${block}`}
        variant="secondary"
        disabled={!name.trim()}
        onPress={() => {
          onAdd({ name: name.trim(), dose: dose.trim() });
          setName("");
          setDose("");
        }}
      />
    </View>
  );
}

export default function LessonScreen() {
  return (
    <RequireAccount>
      <Detail />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  move: { flexDirection: "row", alignItems: "center", gap: 10, paddingTop: 8, borderTopWidth: 1 },
  remove: { width: 40, height: 40, alignItems: "center", justifyContent: "center" },
  add: { gap: 8, paddingTop: 8 },
});
