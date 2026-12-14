/**
 * MobilePremium / MobilePremiumTrainer / MobileSubscription. Digital subscriptions bought on a phone
 * must go through the app store (not built yet), so there is no buy button and no way to the web
 * checkout here; the free trial and the current subscription work.
 */
import { unwrap } from "@forma/shared/api";
import { errorText, lira } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Checkbox, Notice, Segmented } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useLocale, useT } from "../src/lib/auth";
import { confirm } from "../src/lib/confirm";

type Audience = "member" | "trainer";
interface Plan {
  name: string;
  price_month: number;
  price_year: number;
  commission_pct?: number;
}
interface Row {
  label: string;
  feature: string | null;
  free_note?: string;
  paid_note?: string;
}
interface Catalog {
  plans: Record<string, Plan>;
  comparison: Record<Audience, Row[]>;
}

function Premium() {
  const t = useT();
  const qc = useQueryClient();
  const locale = useLocale();
  const { canTrain, reload } = useAuth();
  const params = useLocalSearchParams<{ audience?: string }>();
  const [audience, setAudience] = useState<Audience>(
    params.audience === "trainer" && canTrain ? "trainer" : "member",
  );
  const [period, setPeriod] = useState<"month" | "year">("year");
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState<"trial" | "cancel" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const catalog = useQuery({
    queryKey: ["plans"],
    staleTime: Infinity,
    queryFn: async () => (await unwrap(api.GET("/api/v1/plans"))) as unknown as Catalog,
  });
  const sub = useQuery({
    queryKey: ["subscription", audience],
    queryFn: () => unwrap(api.GET("/api/v1/subscription", { params: { query: { audience } } })),
  });
  const c = catalog.data;
  const s = sub.data;
  if (!c || !s)
    return (
      <Page title={t.premium.title}>
        <StateScreen
          kind={catalog.isError || sub.isError ? "error" : "loading"}
          onAction={() => {
            void catalog.refetch();
            void sub.refetch();
          }}
        />
      </Page>
    );
  const [freeSlug, paidSlug] = audience === "member" ? ["free", "premium"] : ["standard", "pro"];
  const free = c.plans[freeSlug]!;
  const paid = c.plans[paidSlug]!;
  const day = s.access_until
    ? new Date(s.access_until).toLocaleDateString(locale, { day: "numeric", month: "long" })
    : "";
  const price = (n: number) => `₺${n.toLocaleString(locale, { maximumFractionDigits: 0 })}`;
  const onPaid = s.plan === paidSlug;

  const run = async (kind: "trial" | "cancel", call: () => Promise<unknown>) => {
    setBusy(kind);
    setError(null);
    try {
      await call();
      await qc.invalidateQueries({ queryKey: ["subscription"] });
      await qc.invalidateQueries({ queryKey: ["earnings"] });
      await reload(); // plan features come with /me
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };
  const trial = () =>
    run("trial", () =>
      unwrap(api.POST("/api/v1/subscription/trial", { body: { plan: paidSlug as "premium", period } })),
    );
  const cancel = async () => {
    if (await confirm(t.premium.canceled, t.premium.cancel, t.premium.back))
      await run("cancel", () => unwrap(api.POST("/api/v1/subscription/cancel", { body: { audience } })));
  };

  const list = (isPaid: boolean) =>
    c.comparison[audience].map((r) => {
      const on = isPaid || r.feature === null;
      const note = isPaid ? r.paid_note : r.free_note;
      const text = note ? `${r.label} · ${note}` : r.label;
      return (
        <Text key={r.label} variant="label" tone={on ? "body" : "secondary"}>
          {on ? "✓" : "–"} {text}
        </Text>
      );
    });

  return (
    <Page title={t.premium.title}>
      {audience === "member" ? <Text tone="secondary">{t.premium.lead}</Text> : null}
      {canTrain ? (
        <Segmented
          label={t.premium.badge}
          value={audience}
          onChange={(v) => {
            setAudience(v);
            setAgree(false);
            setError(null);
          }}
          options={[
            ["member", t.premium.forMembers],
            ["trainer", t.premium.forTrainers],
          ]}
        />
      ) : null}
      {error ? <Notice>{error}</Notice> : null}

      {onPaid ? (
        <Card>
          <Text variant="h3">{fill(t.premium.successTitle, { plan: s.name })}</Text>
          <Text>
            {fill(t.premium[`status_${s.status as "trialing" | "active" | "canceled"}`], { date: day })}
          </Text>
          {s.store ? (
            <Text variant="label" tone="secondary">
              {t.premium.storeManaged}
            </Text>
          ) : s.status === "trialing" ? (
            <Button
              label={t.premium.cancel}
              variant="secondary"
              loading={busy === "cancel"}
              onPress={() => void cancel()}
            />
          ) : s.status === "active" ? (
            <Text variant="label" tone="secondary">
              {t.pay.noRenew}
            </Text>
          ) : null}
        </Card>
      ) : null}

      <Segmented
        label={t.premium.yearly}
        value={period}
        onChange={setPeriod}
        options={[
          ["month", t.premium.monthly],
          ["year", `${t.premium.yearly} · ${t.premium.save}`],
        ]}
      />
      <Card>
        <Text variant="h3">{paid.name}</Text>
        <Text variant="title">
          {price(period === "year" ? paid.price_year / 12 : paid.price_month)} {t.premium.perMonth}
        </Text>
        <Text variant="small" tone="secondary">
          {[
            period === "year"
              ? fill(t.premium.billedYearly, { price: price(paid.price_year) })
              : t.premium.billedMonthly,
            paid.commission_pct ? fill(t.premium.commission, { n: paid.commission_pct }) : "",
          ]
            .filter(Boolean)
            .join(" · ")}
        </Text>
        {list(true)}
        {!onPaid && s.trial_available ? (
          <View style={styles.trial}>
            <Checkbox checked={agree} onChange={setAgree}>
              {t.premium.agree}
            </Checkbox>
            <Button
              label={t.premium.tryFree}
              disabled={!agree}
              loading={busy === "trial"}
              onPress={() => void trial()}
            />
            <Text variant="small" tone="secondary">
              {t.mobile.trialLegal}
            </Text>
          </View>
        ) : null}
        <Text variant="small" tone="secondary">
          {t.mobile.storeSoon}
        </Text>
      </Card>
      <Card>
        <Text variant="h3">{free.name}</Text>
        {free.commission_pct ? (
          <Text variant="small" tone="secondary">
            {fill(t.premium.commission, { n: free.commission_pct })}
          </Text>
        ) : null}
        {list(false)}
      </Card>
      <History />
    </Page>
  );
}

/** Lesson and web payments of this account. */
function History() {
  const t = useT();
  const locale = useLocale();
  const orders = useQuery({
    queryKey: ["orders"],
    queryFn: () => unwrap(api.GET("/api/v1/payments/orders")),
  });
  if (!orders.data?.length) return null;
  return (
    <Card>
      <Text variant="h3">{t.pay.history}</Text>
      {orders.data.map((o) => (
        <View key={o.order_id}>
          <Text variant="bodyStrong">{fill(t.pay.amount, { n: lira(o.amount) })}</Text>
          <Text variant="small" tone="secondary">
            {[
              new Date(o.created_at).toLocaleDateString(locale),
              o.description,
              t.pay[`status_${o.status as "paid"}`],
              o.refunded_amount > 0 ? fill(t.pay.refunded, { n: lira(o.refunded_amount) }) : "",
            ]
              .filter(Boolean)
              .join(" · ")}
          </Text>
        </View>
      ))}
    </Card>
  );
}

export default function PremiumScreen() {
  return (
    <RequireAccount>
      <Premium />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({ trial: { gap: 8 } });
