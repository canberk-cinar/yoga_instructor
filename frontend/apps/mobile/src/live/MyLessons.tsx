/** The member's classes and confirmed online lessons, with the room button when it is open. */
import { unwrap } from "@forma/shared/api";
import { roomOpen } from "@forma/shared/domain";
import { useQuery } from "@tanstack/react-query";
import { StyleSheet, View } from "react-native";

import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useLessonTime } from "../lib/lesson";
import { EnterRoom } from "./EnterRoom";

export function MyLessons() {
  const t = useT();
  const time = useLessonTime();
  const classes = useQuery({
    queryKey: ["my-classes"],
    queryFn: () => unwrap(api.GET("/api/v1/classes/mine")),
    refetchInterval: 60_000, // the room opens while the screen is up
  });
  const bookings = useQuery({
    queryKey: ["bookings", "member"],
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "member" } } })),
    refetchInterval: 60_000,
  });
  const upcoming = (classes.data ?? []).filter((c) => c.status === "scheduled");
  const lessons = (bookings.data ?? []).filter(
    (b) => b.status === "confirmed" && b.mode === "online" && !b.ended,
  );
  if (!upcoming.length && !lessons.length) return null;
  return (
    <Card>
      <Text variant="h3">{t.live.mine}</Text>
      {upcoming.map((c) => (
        <View key={c.class_id} style={styles.item}>
          <Text variant="bodyStrong">{c.title}</Text>
          <Text variant="label" tone="body">
            {time.when(c.starts_at)} · {c.my_status === "waitlisted" ? t.live.waitlisted : c.trainer_name}
          </Text>
          {c.mode === "online" && c.my_status === "enrolled" ? (
            <EnterRoom kind="class" id={c.class_id} open={c.room_open} />
          ) : null}
        </View>
      ))}
      {lessons.map((b) => (
        <View key={b.booking_id} style={styles.item}>
          <Text variant="bodyStrong">{b.other_name}</Text>
          <Text variant="label" tone="body">
            {time.when(b.starts_at)} · {t.booking.mode_online}
          </Text>
          <EnterRoom kind="booking" id={b.booking_id} open={roomOpen(b.starts_at, b.minutes)} />
        </View>
      ))}
    </Card>
  );
}

const styles = StyleSheet.create({ item: { gap: 6 } });
