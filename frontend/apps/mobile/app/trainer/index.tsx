/** MobileTrainerHome: the next lesson, waiting requests, today and the trainer's tools. */
import { unwrap } from "@forma/shared/api";
import { roomOpen } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { HomeHeader } from "../../src/components/HomeHeader";
import { MenuList } from "../../src/components/MenuList";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useAuth, useT } from "../../src/lib/auth";
import { dayKey, useLessonTime } from "../../src/lib/lesson";
import { useTheme } from "../../src/theme";
import { useTrainerBookings } from "../../src/trainer/bookings";

export default function TrainerHome() {
  const t = useT();
  const router = useRouter();
  const time = useLessonTime();
  const { c } = useTheme();
  const { me } = useAuth();
  const bookings = useTrainerBookings();
  const availability = useQuery({
    queryKey: ["availability"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/availability")),
  });
  if (!me) return null;
  const all = bookings.data ?? [];
  const pending = all.filter((b) => b.status === "requested" && !b.ended).length;
  const confirmed = all
    .filter((b) => b.status === "confirmed" || b.status === "completed")
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  const next = confirmed.find((b) => !b.ended);
  const now = new Date();
  const today = confirmed.filter((b) => dayKey(b.starts_at) === dayKey(now.toISOString()));
  const place = (b: (typeof all)[number]) => b.gym?.name ?? t.booking.mode_online;

  return (
    <Screen>
      <HomeHeader />

      {bookings.isPending ? <StateScreen kind="loading" compact /> : null}
      {bookings.isError ? (
        <StateScreen kind="error" compact onAction={() => void bookings.refetch()} />
      ) : null}
      {next ? (
        <Card tint={c.brandDark}>
          <Text variant="small" color="#C9F26B">
            {fill(t.mobile.nextLesson, { time: time.when(next.starts_at) })}
          </Text>
          <Text variant="title" color="#FFFFFF">
            {next.other_name}
          </Text>
          <Text variant="label" color="#FFFFFF">
            {[place(next), next.shared_summary].filter(Boolean).join(" · ")}
          </Text>
          {next.mode === "online" && roomOpen(next.starts_at, next.minutes) ? (
            <Button
              label={t.live.enter}
              variant="lime"
              onPress={() => router.push(`/room/booking/${next.booking_id}`)}
            />
          ) : null}
        </Card>
      ) : null}

      {pending ? (
        <Pressable onPress={() => router.push("/trainer/requests")} accessibilityRole="button">
          <Card tint={c.warningBg}>
            <Text variant="bodyStrong" color={c.warningText}>
              {fill(t.mobile.pendingCount, { n: pending })}
            </Text>
            <Text variant="label" color={c.warningText}>
              {t.mobile.pendingHint}
            </Text>
          </Card>
        </Pressable>
      ) : null}

      <Card>
        <Text variant="h3">{t.mobile.todayLessons}</Text>
        {!today.length ? <Text tone="secondary">{t.mobile.noLessonsToday}</Text> : null}
        {today.map((b) => (
          <View key={b.booking_id} style={[styles.lesson, { borderTopColor: c.line }]}>
            <Text variant="bodyStrong">{time.hhmm(b.starts_at)}</Text>
            <View style={styles.fill}>
              <Text variant="bodyStrong">{b.other_name}</Text>
              <Text variant="small" tone="secondary">
                {place(b)}
              </Text>
            </View>
          </View>
        ))}
      </Card>

      <MenuList
        items={[
          {
            label: availability.data
              ? `${t.booking.availability} · ${fill(t.mobile.openHours, { n: availability.data.slots.length })}`
              : t.booking.availability,
            onPress: () => router.push("/availability"),
          },
          { label: t.live.groupsTitle, onPress: () => router.push("/trainer-classes") },
          { label: t.income.title, onPress: () => router.push("/earnings") },
          { label: t.mobile.myReviews, onPress: () => router.push("/reviews") },
          { label: t.inbox.tabMsgs, onPress: () => router.push("/messages") },
          { label: t.studio.assistTitle, onPress: () => router.push("/assistant") },
          { label: t.studio.libTitle, onPress: () => router.push("/lessons") },
          { label: t.studio.studioTitle, onPress: () => router.push("/shorts") },
          { label: t.studio.tabAnim, onPress: () => router.push("/animations") },
          { label: t.mobile.profileTitle, onPress: () => router.push("/profile") },
        ]}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  lesson: { flexDirection: "row", gap: 14, paddingTop: 10, borderTopWidth: 1, alignItems: "center" },
});
