/** MobileTrainerRequests: accept or decline, then the upcoming lessons. */
import { unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";
import { errorText, roomOpen } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../src/components/Button";
import { Notice } from "../../src/components/Form";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";
import { useLessonTime } from "../../src/lib/lesson";
import { EnterRoom } from "../../src/live/EnterRoom";
import { useTrainerBookings } from "../../src/trainer/bookings";

type Booking = Schemas["BookingOut"];

export default function Requests() {
  const t = useT();
  const qc = useQueryClient();
  const time = useLessonTime();
  const bookings = useTrainerBookings();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const all = [...(bookings.data ?? [])].sort((a, b) => a.starts_at.localeCompare(b.starts_at));
  const pending = all.filter((b) => b.status === "requested" && !b.ended);
  const upcoming = all.filter((b) => b.status === "confirmed" && !b.ended);

  const act = async (id: string, what: "accept" | "decline") => {
    setBusy(id + what);
    setError(null);
    const path =
      what === "accept" ? "/api/v1/bookings/{booking_id}/accept" : "/api/v1/bookings/{booking_id}/decline";
    try {
      await unwrap(api.POST(path, { params: { path: { booking_id: id } } }));
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      // Also after a refusal: the request may have been withdrawn meanwhile.
      await qc.invalidateQueries({ queryKey: ["bookings"] });
      setBusy(null);
    }
  };

  const line = (b: Booking) =>
    [
      time.when(b.starts_at),
      t.booking[`mode_${b.mode as "online"}`],
      b.gym?.name,
      fill(t.booking.price, { n: b.price }),
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <Screen>
      <Text variant="title">{t.mobile.requests}</Text>
      {error ? <Notice>{error}</Notice> : null}
      {bookings.isPending ? <StateScreen kind="loading" compact /> : null}
      {bookings.isError ? (
        <StateScreen kind="error" compact onAction={() => void bookings.refetch()} />
      ) : null}
      {bookings.data && !pending.length ? (
        <StateScreen kind="empty" compact title={t.booking.requestsEmpty} />
      ) : null}
      {pending.map((b) => (
        <Card key={b.booking_id}>
          <Text variant="bodyStrong">{b.other_name}</Text>
          <Text variant="label" tone="body">
            {line(b)}
          </Text>
          {b.note ? <Text tone="body">“{b.note}”</Text> : null}
          {b.shared_summary ? (
            <Text variant="small" tone="secondary">
              {t.booking.sharedSummary}: {b.shared_summary}
            </Text>
          ) : null}
          <Button
            label={t.booking.accept}
            loading={busy === b.booking_id + "accept"}
            disabled={busy !== null}
            accessibilityHint={b.other_name}
            onPress={() => void act(b.booking_id, "accept")}
          />
          <Button
            label={t.booking.decline}
            variant="secondary"
            loading={busy === b.booking_id + "decline"}
            disabled={busy !== null}
            accessibilityHint={b.other_name}
            onPress={() => void act(b.booking_id, "decline")}
          />
        </Card>
      ))}
      <Text variant="h3">{t.booking.lessons}</Text>
      {bookings.data && !upcoming.length ? <Text tone="secondary">{t.booking.lessonsEmpty}</Text> : null}
      {upcoming.map((b) => (
        <Card key={b.booking_id}>
          <Text variant="bodyStrong">{b.other_name}</Text>
          <Text variant="label" tone="body">
            {line(b)}
          </Text>
          {b.mode === "online" ? (
            <EnterRoom kind="booking" id={b.booking_id} open={roomOpen(b.starts_at, b.minutes)} />
          ) : null}
        </Card>
      ))}
    </Screen>
  );
}
