import { unwrap } from "@forma/shared/api";
import { type Bbox, branchLabel, clampBbox, MAP_START } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { GymMap } from "../../src/booking/GymMap";
import { TrainerPhoto } from "../../src/booking/TrainerPhoto";
import { Button } from "../../src/components/Button";
import { Segmented } from "../../src/components/Form";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Chip } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useLocale, useT } from "../../src/lib/auth";
import { useCatalog } from "../../src/lib/catalog";
import { useTheme } from "../../src/theme";

type Tab = "gyms" | "trainers";

/** MobileMap: the gyms on a map with a list under it, and the trainer list. */
export default function Explore() {
  const t = useT();
  const router = useRouter();
  const { c } = useTheme();
  const [tab, setTab] = useState<Tab>("gyms");
  return (
    <SafeAreaView edges={["top"]} style={[styles.fill, { backgroundColor: c.page }]}>
      <View style={styles.head}>
        <Text variant="title">{t.booking.exploreTitle}</Text>
        <Segmented
          label={t.booking.exploreTitle}
          value={tab}
          onChange={setTab}
          options={[
            ["gyms", t.booking.tabGyms],
            ["trainers", t.booking.tabTrainers],
          ]}
        />
        <Button label={t.booking.myBookings} variant="ghost" onPress={() => router.push("/bookings")} />
      </View>
      {tab === "gyms" ? <Gyms /> : <Trainers />}
    </SafeAreaView>
  );
}

function Gyms() {
  const t = useT();
  const router = useRouter();
  const { c } = useTheme();
  const [bbox, setBbox] = useState<Bbox>(MAP_START);
  const [selected, setSelected] = useState<string | null>(null);
  const gyms = useQuery({
    queryKey: ["gyms", bbox.map((x) => x.toFixed(3)).join(",")],
    placeholderData: keepPreviousData,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/gyms", { params: { query: { bbox: bbox.map((x) => x.toFixed(5)).join(",") } } }),
      ),
  });
  const list = gyms.data ?? [];
  // The gym picked on the map comes first, so it is on screen without scrolling.
  const ordered = [...list].sort((a, b) => Number(b.gym_id === selected) - Number(a.gym_id === selected));
  return (
    <View style={styles.fill}>
      <View>
        <GymMap
          points={list.map((g) => ({ id: g.gym_id, name: g.name, lat: g.lat, lon: g.lon }))}
          selected={selected}
          onSelect={setSelected}
          onMove={(b) => setBbox(clampBbox(b))}
          label={t.booking.mapLabel}
        />
      </View>
      <ScrollView contentContainerStyle={styles.list}>
        {gyms.isPending ? <StateScreen kind="loading" compact /> : null}
        {gyms.isError ? <StateScreen kind="error" compact onAction={() => void gyms.refetch()} /> : null}
        {gyms.data ? (
          <Text variant="label" tone="secondary" accessibilityLiveRegion="polite">
            {list.length ? fill(t.booking.gymsCount, { n: list.length }) : t.booking.gymsEmpty}
          </Text>
        ) : null}
        {ordered.map((g) => (
          <Pressable
            key={g.gym_id}
            onPress={() => router.push(`/gyms/${g.gym_id}`)}
            accessibilityRole="button"
          >
            <Card style={g.gym_id === selected ? { borderColor: c.brand, borderWidth: 2 } : undefined}>
              <Text variant="bodyStrong">{g.name}</Text>
              <Text variant="label" tone="secondary">
                {[
                  g.address ?? g.district,
                  g.trainers ? fill(t.booking.trainersHere, { n: g.trainers }) : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </Text>
            </Card>
          </Pressable>
        ))}
        <Text variant="small" tone="secondary">
          {t.booking.attribution}
        </Text>
      </ScrollView>
    </View>
  );
}

function Trainers() {
  const t = useT();
  const router = useRouter();
  const catalog = useCatalog();
  const locale = useLocale();
  const [branch, setBranch] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["trainers", branch],
    queryFn: () => unwrap(api.GET("/api/v1/trainers", { params: { query: branch ? { branch } : {} } })),
  });
  return (
    <ScrollView contentContainerStyle={styles.list}>
      <View style={styles.chips}>
        <Chip label={t.trainer.allBranches} selected={branch === null} onPress={() => setBranch(null)} />
        {catalog.data?.branches.map((b) => (
          <Chip key={b.slug} label={b.tr} selected={branch === b.slug} onPress={() => setBranch(b.slug)} />
        ))}
      </View>
      {list.isPending ? <StateScreen kind="loading" compact /> : null}
      {list.isError ? <StateScreen kind="error" compact onAction={() => void list.refetch()} /> : null}
      {list.data && !list.data.length ? (
        <StateScreen kind="empty" compact title={t.trainer.listEmpty} />
      ) : null}
      {list.data?.map((p) => (
        <Pressable
          key={p.user_id}
          onPress={() => router.push(`/trainers/${p.user_id}`)}
          accessibilityRole="button"
        >
          <Card>
            <View style={styles.row}>
              <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} />
              <View style={styles.fill}>
                <Text variant="bodyStrong">{p.display_name}</Text>
                <Text variant="label" tone="secondary">
                  {[
                    fill(t.trainer.experience, { n: p.experience_years }),
                    p.city,
                    p.rating_avg ? `★ ${p.rating_avg.toLocaleString(locale)}` : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </Text>
              </View>
            </View>
            {p.headline ? <Text>{p.headline}</Text> : null}
            <Text variant="label" tone="secondary">
              {p.branches.map((b) => branchLabel(catalog.data, b)).join(" · ")}
            </Text>
          </Card>
        </Pressable>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  head: { paddingHorizontal: 20, paddingTop: 12, gap: 10 },
  list: { padding: 20, gap: 12 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 12 },
});
