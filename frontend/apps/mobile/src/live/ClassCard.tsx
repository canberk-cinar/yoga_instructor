/** One group class in the catalog: seat, waitlist, payment. */
import { unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";
import { branchLabel, errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useState } from "react";

import { Button } from "../components/Button";
import { Notice } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useCatalog } from "../lib/catalog";
import { useLessonTime } from "../lib/lesson";

export function ClassCard({ c }: { c: Schemas["ClassOut"] }) {
  const t = useT();
  const qc = useQueryClient();
  const router = useRouter();
  const catalog = useCatalog();
  const time = useLessonTime();
  const [busy, setBusy] = useState<"seat" | "pay" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const path = { class_id: c.class_id };

  const run = async (kind: "seat" | "pay", call: () => Promise<unknown>) => {
    setBusy(kind);
    setError(null);
    try {
      await call();
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      await qc.invalidateQueries({ queryKey: ["classes"] });
      await qc.invalidateQueries({ queryKey: ["my-classes"] });
      setBusy(null);
    }
  };
  const enroll = () =>
    run("seat", () => unwrap(api.POST("/api/v1/classes/{class_id}/enroll", { params: { path } })));
  const leave = () =>
    run("seat", () => unwrap(api.POST("/api/v1/classes/{class_id}/leave", { params: { path } })));
  const pay = () =>
    run("pay", async () => {
      const checkout = await unwrap(api.POST("/api/v1/payments/class/{class_id}", { params: { path } }));
      // The card page belongs to the payment provider; the server learns the result from the provider.
      await WebBrowser.openBrowserAsync(checkout.page_url);
    });

  return (
    <Card>
      <Text variant="small" tone="secondary">
        {[
          c.mode === "online" ? t.booking.mode_online : (c.gym?.name ?? t.booking.mode_in_person),
          t.live[`level_${c.level as "all"}`],
        ].join(" · ")}
      </Text>
      <Text variant="h3">{c.title}</Text>
      <Text variant="label" tone="body">
        {branchLabel(catalog.data, c.branch)} · {time.when(c.starts_at)} · {c.minutes} dk
      </Text>
      <Text variant="small" tone="secondary">
        {[
          fill(t.live.spots, { n: c.enrolled, cap: c.capacity }),
          c.waitlisted ? fill(t.live.waitlist, { n: c.waitlisted }) : "",
          fill(t.live.minNote, { n: c.min_participants }),
        ]
          .filter(Boolean)
          .join(" · ")}
      </Text>
      <Text variant="bodyStrong">{c.price ? fill(t.live.perPerson, { n: c.price }) : t.live.free}</Text>
      <Button
        label={c.trainer_name}
        variant="ghost"
        onPress={() => router.push(`/trainers/${c.trainer_id}`)}
      />
      {error ? <Notice>{error}</Notice> : null}
      {c.my_status ? (
        <>
          <Text variant="bodyStrong" tone="brand">
            {c.my_status === "enrolled" ? t.live.enrolled : t.live.waitlisted}
          </Text>
          {c.my_status === "enrolled" && !c.my_paid && c.price > 0 ? (
            <>
              <Button
                label={fill(t.pay.pay, { n: c.price })}
                loading={busy === "pay"}
                onPress={() => void pay()}
              />
              <Text variant="small" tone="secondary">
                {t.pay.payDeadline}
              </Text>
            </>
          ) : null}
          {c.my_paid && c.price > 0 ? <Text variant="small">{t.pay.paid}</Text> : null}
          <Button
            label={t.live.leave}
            variant="secondary"
            loading={busy === "seat"}
            accessibilityHint={c.title}
            onPress={() => void leave()}
          />
        </>
      ) : (
        <Button
          label={c.enrolled >= c.capacity ? t.live.joinWaitlist : t.live.enroll}
          loading={busy === "seat"}
          accessibilityHint={c.title}
          onPress={() => void enroll()}
        />
      )}
    </Card>
  );
}
