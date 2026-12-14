/** MobileLive / LiveCatalogM: group classes, plus the member's own classes and online lessons. */
import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ScrollView, StyleSheet } from "react-native";

import { Segmented } from "../../src/components/Form";
import { StateScreen } from "../../src/components/StateScreen";
import { Chip, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";
import { useCatalog } from "../../src/lib/catalog";
import { ClassCard } from "../../src/live/ClassCard";
import { MyLessons } from "../../src/live/MyLessons";

export default function Live() {
  const t = useT();
  const catalog = useCatalog();
  const [branch, setBranch] = useState<string | null>(null);
  const [mode, setMode] = useState<"all" | "online" | "in_person">("all");
  const list = useQuery({
    queryKey: ["classes", branch, mode],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/classes", {
          params: { query: { ...(branch ? { branch } : {}), ...(mode !== "all" ? { mode } : {}) } },
        }),
      ),
  });
  return (
    <Screen>
      <Text variant="title">{t.live.title}</Text>
      <Text tone="secondary">{t.live.lead}</Text>
      <MyLessons />
      <Segmented
        label={t.live.mode}
        value={mode}
        onChange={setMode}
        options={[
          ["all", t.live.allModes],
          ["online", t.booking.mode_online],
          ["in_person", t.booking.mode_in_person],
        ]}
      />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
        <Chip label={t.trainer.allBranches} selected={branch === null} onPress={() => setBranch(null)} />
        {catalog.data?.branches.map((b) => (
          <Chip key={b.slug} label={b.tr} selected={branch === b.slug} onPress={() => setBranch(b.slug)} />
        ))}
      </ScrollView>
      {list.isPending ? <StateScreen kind="loading" compact /> : null}
      {list.isError ? <StateScreen kind="error" compact onAction={() => void list.refetch()} /> : null}
      {list.data && !list.data.length ? <StateScreen kind="empty" compact title={t.live.empty} /> : null}
      {list.data?.map((c) => (
        <ClassCard key={c.class_id} c={c} />
      ))}
      <Text variant="small" tone="secondary">
        {t.live.payNote}
      </Text>
    </Screen>
  );
}

const styles = StyleSheet.create({ chips: { gap: 8 } });
