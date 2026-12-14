/** One booking of the member: pay, cancel before the lesson, review after it. */
import { unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";
import { errorText, roomOpen } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQueryClient } from "@tanstack/react-query";
import * as WebBrowser from "expo-web-browser";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Notice } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { useLessonTime } from "../lib/lesson";
import { EnterRoom } from "../live/EnterRoom";
import { useTheme } from "../theme";

export function BookingCard({ b }: { b: Schemas["BookingOut"] }) {
  const t = useT();
  const qc = useQueryClient();
  const time = useLessonTime();
  const { c } = useTheme();
  const [busy, setBusy] = useState<"pay" | "cancel" | "review" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const path = { booking_id: b.booking_id };

  const run = async (kind: "pay" | "cancel" | "review", call: () => Promise<unknown>) => {
    setBusy(kind);
    setError(null);
    try {
      await call();
      await qc.invalidateQueries({ queryKey: ["bookings"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };

  const pay = () =>
    run("pay", async () => {
      const checkout = await unwrap(api.POST("/api/v1/payments/booking/{booking_id}", { params: { path } }));
      // The card page belongs to the payment provider; the server learns the result from the provider.
      await WebBrowser.openBrowserAsync(checkout.page_url);
    });

  const cancel = async () => {
    const refund = b.paid ? (b.free_cancel ? t.pay.refundFull : t.booking.cancelLate) : "";
    const ok = await confirm(
      [t.booking.cancelConfirm, refund].filter(Boolean).join("\n\n"),
      t.booking.cancelYes,
      t.booking.cancelNo,
    );
    if (ok)
      await run("cancel", () =>
        unwrap(api.POST("/api/v1/bookings/{booking_id}/cancel", { params: { path } })),
      );
  };

  const review = () =>
    run("review", () =>
      unwrap(
        api.POST("/api/v1/bookings/{booking_id}/review", {
          params: { path },
          body: { rating, comment: comment.trim() || null },
        }),
      ),
    );

  const open = !b.ended && (b.status === "requested" || b.status === "confirmed");
  const good = b.status === "confirmed" || b.status === "completed";
  const tag = good
    ? { bg: c.brandLight, fg: c.brandOnLight }
    : b.status === "requested"
      ? { bg: c.warningBg, fg: c.warningText }
      : { bg: c.negativeBg, fg: c.negativeText };
  return (
    <Card>
      <View style={styles.head}>
        <Text variant="bodyStrong" style={styles.fill}>
          {b.other_name}
        </Text>
        {b.paid ? <Text variant="small">{t.pay.paid}</Text> : null}
        <View style={[styles.tag, { backgroundColor: tag.bg }]}>
          <Text variant="small" color={tag.fg}>
            {t.booking[`status_${b.status as "requested"}`] ?? b.status}
          </Text>
        </View>
      </View>
      <Text variant="label" tone="body">
        {[
          time.when(b.starts_at),
          t.booking[`mode_${b.mode as "online"}`],
          b.gym?.name,
          fill(t.booking.price, { n: b.price }),
        ]
          .filter(Boolean)
          .join(" · ")}
      </Text>
      {error ? <Notice>{error}</Notice> : null}
      {b.status === "confirmed" && b.mode === "online" && !b.ended ? (
        <EnterRoom kind="booking" id={b.booking_id} open={roomOpen(b.starts_at, b.minutes)} />
      ) : null}
      {b.status === "confirmed" && !b.paid && b.price > 0 && !b.ended ? (
        <>
          <Button
            label={fill(t.pay.pay, { n: b.price })}
            loading={busy === "pay"}
            onPress={() => void pay()}
          />
          <Text variant="small" tone="secondary">
            {t.pay.payDeadline}
          </Text>
        </>
      ) : null}
      {open ? (
        <Button
          label={t.booking.cancel}
          variant="secondary"
          loading={busy === "cancel"}
          onPress={() => void cancel()}
        />
      ) : null}
      {b.can_review && !reviewing ? (
        <Button label={t.booking.review} onPress={() => setReviewing(true)} />
      ) : null}
      {b.can_review && reviewing ? (
        <>
          <Text variant="bodyStrong">{t.booking.rating}</Text>
          <View style={styles.stars}>
            {[1, 2, 3, 4, 5].map((n) => (
              <Pressable
                key={n}
                onPress={() => setRating(n)}
                accessibilityRole="button"
                accessibilityLabel={fill(t.booking.star, { n })}
                accessibilityState={{ selected: rating === n }}
                style={styles.star}
              >
                <Text variant="title" color={n <= rating ? "#C99A00" : c.lineMuted}>
                  ★
                </Text>
              </Pressable>
            ))}
          </View>
          <Field
            label={t.booking.comment}
            value={comment}
            onChangeText={setComment}
            maxLength={600}
            multiline
          />
          <Button
            label={t.booking.sendReview}
            disabled={rating === 0}
            loading={busy === "review"}
            onPress={() => void review()}
          />
        </>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  head: { flexDirection: "row", alignItems: "center", gap: 8 },
  tag: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  stars: { flexDirection: "row", gap: 4 },
  star: { minWidth: 44, minHeight: 44, alignItems: "center", justifyContent: "center" },
});
