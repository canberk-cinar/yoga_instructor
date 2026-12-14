import { unwrap } from "@forma/shared/api";
import { branchLabel, errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import * as WebBrowser from "expo-web-browser";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { TrainerPhoto } from "../../../src/booking/TrainerPhoto";
import { Button } from "../../../src/components/Button";
import { Notice } from "../../../src/components/Form";
import { MenuList } from "../../../src/components/MenuList";
import { Page } from "../../../src/components/Page";
import { RequireAccount } from "../../../src/components/RequireAccount";
import { StateScreen } from "../../../src/components/StateScreen";
import { Card, Chip } from "../../../src/components/Surface";
import { Text } from "../../../src/components/Text";
import { api, baseUrl } from "../../../src/lib/api";
import { useAuth, useLocale, useT } from "../../../src/lib/auth";
import { useCatalog } from "../../../src/lib/catalog";

/** MobilePortfolio. */
function Portfolio() {
  const t = useT();
  const router = useRouter();
  const { me } = useAuth();
  const catalog = useCatalog();
  const locale = useLocale();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const profile = useQuery({
    queryKey: ["trainer", id],
    queryFn: () => unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: id } } })),
  });
  const reviews = useQuery({
    queryKey: ["reviews", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/trainers/{trainer_id}/reviews", { params: { path: { trainer_id: id } } })),
  });
  const p = profile.data;
  if (!p)
    return (
      <Page title={t.booking.tabTrainers}>
        <StateScreen kind={profile.isError ? "error" : "loading"} onAction={() => void profile.refetch()} />
      </Page>
    );
  const own = me?.user.user_id === p.user_id;
  const prices: Array<["online" | "in_person", number]> = [];
  if ((p.place === "online" || p.place === "both") && p.price_online) prices.push(["online", p.price_online]);
  if ((p.place === "in_person" || p.place === "both") && p.price_in_person)
    prices.push(["in_person", p.price_in_person]);

  const message = async () => {
    setBusy(true);
    setError(null);
    try {
      const c = await unwrap(api.POST("/api/v1/conversations", { body: { trainer_id: p.user_id } }));
      router.push(`/messages/${c.conversation_id}`);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page title={p.display_name}>
      <View style={styles.head}>
        <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} size={88} />
        <View style={styles.fill}>
          {p.headline ? (
            <Text variant="bodyStrong" tone="brand">
              {p.headline}
            </Text>
          ) : null}
          <Text variant="label" tone="secondary">
            {[
              fill(t.trainer.experience, { n: p.experience_years }),
              t.trainer[`place_${p.place as "online" | "in_person" | "both"}`],
              p.city,
            ]
              .filter(Boolean)
              .join(" · ")}
          </Text>
          {p.rating_avg ? (
            <Text variant="label">
              {fill(t.booking.ratingLine, {
                avg: p.rating_avg.toLocaleString(locale),
                count: p.rating_count,
                lessons: p.lessons,
              })}
            </Text>
          ) : null}
        </View>
      </View>
      <View style={styles.chips}>
        {p.branches.map((b) => (
          <Chip key={b} label={branchLabel(catalog.data, b)} />
        ))}
      </View>
      {!own ? (
        <View style={styles.actions}>
          {prices.length ? (
            <Button label={t.trainer.book} onPress={() => router.push(`/trainers/${p.user_id}/book`)} />
          ) : (
            <Button label={t.trainer.bookSoon} disabled />
          )}
          <Button
            label={t.trainer.message}
            variant="secondary"
            loading={busy}
            onPress={() => void message()}
          />
        </View>
      ) : null}
      {error ? <Notice>{error}</Notice> : null}
      {prices.length ? (
        <Card>
          {prices.map(([mode, price]) => (
            <Text key={mode}>
              {t.booking[`mode_${mode}`]} · {fill(t.booking.price, { n: price })}
            </Text>
          ))}
        </Card>
      ) : null}
      {p.bio ? (
        <Card>
          <Text variant="h3">{t.trainer.about}</Text>
          <Text tone="body">{p.bio}</Text>
        </Card>
      ) : null}
      {p.gyms.length ? (
        <MenuList
          items={p.gyms.map((g) => ({ label: g.name, onPress: () => router.push(`/gyms/${g.gym_id}`) }))}
        />
      ) : null}
      {p.certificates.length ? (
        <Card>
          <Text variant="h3">{t.trainer.certificates}</Text>
          {p.certificates.map((c) => (
            <Text key={c}>
              {c} · {t.trainer.verified}
            </Text>
          ))}
        </Card>
      ) : null}
      {p.shorts?.length ? (
        <Card>
          <Text variant="h3">{t.trainer.shortsTitle}</Text>
          {p.shorts.map((v) => (
            <Button
              key={v.clip_id}
              label={v.title}
              variant="secondary"
              icon="live"
              // A signed, short-lived media address: the in-app browser plays it without the session.
              onPress={() => void WebBrowser.openBrowserAsync(new URL(v.video_url, baseUrl).toString())}
            />
          ))}
        </Card>
      ) : null}
      {reviews.data ? (
        <Card>
          <Text variant="h3">{t.booking.reviews}</Text>
          {!reviews.data.items.length ? <Text tone="secondary">{t.booking.reviewsEmpty}</Text> : null}
          {reviews.data.items.map((r) => (
            <View key={r.review_id}>
              <Text
                variant="bodyStrong"
                accessibilityLabel={`${r.author}, ${fill(t.booking.star, { n: r.rating })}`}
              >
                {"★".repeat(r.rating)} {r.author}
              </Text>
              {r.comment ? <Text tone="body">{r.comment}</Text> : null}
            </View>
          ))}
        </Card>
      ) : null}
    </Page>
  );
}

export default function PortfolioScreen() {
  return (
    <RequireAccount>
      <Portfolio />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1, gap: 4 },
  head: { flexDirection: "row", gap: 14, alignItems: "center" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  actions: { gap: 10 },
});
