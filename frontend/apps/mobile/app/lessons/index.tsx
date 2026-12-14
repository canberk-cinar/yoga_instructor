/** MobileLessonLibrary: the ready-made lessons and the trainer's own. */
import { unwrap } from "@forma/shared/api";
import type { Lesson } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { Field } from "../../src/components/Field";
import { Segmented } from "../../src/components/Form";
import { Page } from "../../src/components/Page";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Chip } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";
import { useCatalog } from "../../src/lib/catalog";
import { useMyLessons } from "../../src/studio/lessons";

type Level = "beginner" | "intermediate" | "advanced";

function Library() {
  const t = useT();
  const catalog = useCatalog();
  const params = useLocalSearchParams<{ tab?: string }>();
  const [tab, setTab] = useState<"library" | "mine">(params.tab === "mine" ? "mine" : "library");
  const [branch, setBranch] = useState("yoga");
  const [level, setLevel] = useState<Level | null>(null);
  const [max, setMax] = useState(0);
  const [q, setQ] = useState("");
  const list = useQuery({
    queryKey: ["library", branch, level ?? "any", max, q.trim()],
    enabled: tab === "library",
    placeholderData: keepPreviousData,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/lessons/library", {
          params: {
            query: {
              ...(q.trim() ? { q: q.trim() } : { branch }),
              ...(level ? { level } : {}),
              ...(max ? { max_minutes: max } : {}),
              limit: 50,
            },
          },
        }),
      ),
  });
  const mine = useMyLessons(tab === "mine");
  const source = tab === "mine" ? mine : list;
  const items = tab === "mine" ? mine.data : (list.data?.items as unknown as Lesson[] | undefined);
  const counts = list.data?.counts ?? {};

  return (
    <Page title={t.studio.libTitle}>
      <Segmented
        label={t.studio.libTitle}
        value={tab}
        onChange={setTab}
        options={[
          ["library", t.studio.tabLibrary],
          ["mine", t.studio.tabMine],
        ]}
      />
      {tab === "library" ? (
        <>
          {list.data ? (
            <Text variant="label" tone="secondary">
              {fill(t.studio.libStats, {
                b: Object.keys(counts).length,
                n: Object.values(counts).reduce((a, b) => a + b, 0),
              })}
            </Text>
          ) : null}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
            {catalog.data?.branches.map((b) => (
              <Chip
                key={b.slug}
                label={counts[b.slug] ? `${b.tr} · ${counts[b.slug]}` : b.tr}
                selected={branch === b.slug && !q.trim()}
                onPress={() => {
                  setBranch(b.slug);
                  setQ("");
                }}
              />
            ))}
          </ScrollView>
          <View style={styles.wrap}>
            <Chip label={t.studio.allLevels} selected={!level} onPress={() => setLevel(null)} />
            {(["beginner", "intermediate", "advanced"] as const).map((l) => (
              <Chip
                key={l}
                label={t.studio[`level_${l}`]}
                selected={level === l}
                onPress={() => setLevel(l)}
              />
            ))}
          </View>
          <View style={styles.wrap}>
            <Chip label={t.studio.anyLength} selected={!max} onPress={() => setMax(0)} />
            {[30, 45, 60].map((m) => (
              <Chip
                key={m}
                label={fill(t.studio.upTo, { n: m })}
                selected={max === m}
                onPress={() => setMax(m)}
              />
            ))}
          </View>
          <Field label={t.studio.search} value={q} maxLength={80} onChangeText={setQ} />
        </>
      ) : null}

      {!items ? (
        <StateScreen
          kind={source.isError ? "error" : "loading"}
          compact
          onAction={() => void source.refetch()}
        />
      ) : !items.length ? (
        <StateScreen
          kind="empty"
          compact
          title={tab === "mine" ? t.studio.mineEmpty : t.studio.empty}
          body=""
        />
      ) : (
        items.map((l) => <LessonCard key={l.lesson_id} lesson={l} />)
      )}
    </Page>
  );
}

function LessonCard({ lesson: l }: { lesson: Lesson }) {
  const t = useT();
  const router = useRouter();
  const tags = [
    t.studio[`level_${l.level as Level | "all"}`],
    fill(t.studio.minutes, { n: l.minutes }),
    l.library ? (l.status === "approved" ? t.studio.approved : t.studio.draft) : null,
  ];
  return (
    <Card>
      <Text variant="small" tone="secondary">
        {tags.filter(Boolean).join(" · ")}
      </Text>
      <Text variant="h3">{l.title}</Text>
      {l.blurb ? (
        <Text variant="label" tone="secondary">
          {l.blurb}
        </Text>
      ) : null}
      <Button
        label={t.studio.open}
        a11yLabel={`${t.studio.open}: ${l.title}`}
        variant="secondary"
        onPress={() => router.push(`/lessons/${l.lesson_id}`)}
      />
    </Card>
  );
}

export default function LibraryScreen() {
  return (
    <RequireAccount>
      <Library />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  chips: { gap: 8 },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});
