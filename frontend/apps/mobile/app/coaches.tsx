import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { type CoachSlug, coach as coachTokens } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { CoachMark } from "../src/components/CoachMark";
import { Notice } from "../src/components/Form";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card, Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";
import { coachColors, radius, useTheme } from "../src/theme";

const isCoach = (slug: string): slug is CoachSlug => slug in coachTokens;

/** MobileCoaches: pick a coach (saves profile.coach), then start the talk. */
function Coaches() {
  const t = useT();
  const { c, scheme } = useTheme();
  const router = useRouter();
  const { me, setMe } = useAuth();
  const query = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const picked = (me?.profile.coach ?? null) as CoachSlug | null;
  const [saving, setSaving] = useState<string | null>(null);
  const [saveError, setSaveError] = useState(false);

  const pick = async (slug: string) => {
    setSaving(slug);
    setSaveError(false);
    try {
      setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { coach: slug } })));
    } catch {
      setSaveError(true);
    } finally {
      setSaving(null);
    }
  };

  const list = (query.data ?? []).filter((x) => isCoach(x.slug));
  const sel = list.find((x) => x.slug === picked);
  const selColors = picked ? coachColors(picked, scheme) : null;

  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.coaches.title} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <Text tone="secondary">{t.coaches.lead}</Text>
        {query.isPending ? <StateScreen kind="loading" compact /> : null}
        {query.isError ? <StateScreen kind="error" compact onAction={() => void query.refetch()} /> : null}
        {list.map((co) => {
          const slug = co.slug as CoachSlug;
          const on = picked === slug;
          const cc = coachColors(slug, scheme);
          return (
            <Card
              key={slug}
              tint={cc.bg}
              style={
                on ? { borderWidth: 2, borderColor: cc.strong } : { borderWidth: 1, borderColor: cc.line }
              }
            >
              <View style={styles.row}>
                <CoachMark who={slug} size={52} />
                <View style={styles.fill}>
                  <Text variant="h3">{co.name}</Text>
                  <Text variant="label" color={cc.text} style={styles.strong}>
                    {co.focus.tr}
                  </Text>
                </View>
              </View>
              <Text variant="label" tone="body">
                {co.description.tr}
              </Text>
              {!co.ready ? (
                <Text variant="small" color={cc.text}>
                  {t.coaches.soon} · {t.coaches.soonNote}
                </Text>
              ) : null}
              <Button
                label={on ? t.coaches.picked : t.coaches.pick}
                variant={on ? "primary" : "secondary"}
                loading={saving === slug}
                style={on ? { backgroundColor: cc.strong } : null}
                onPress={() => void pick(slug)}
              />
            </Card>
          );
        })}
        {saveError ? <Notice>{t.onboarding.saveError}</Notice> : null}
        {sel && selColors ? (
          <View
            style={[
              styles.start,
              { backgroundColor: c.card, borderColor: c.line, borderLeftColor: selColors.strong },
            ]}
          >
            <Text variant="bodyStrong">{fill(t.mobile.firstTalk, { name: sel.name })}</Text>
            <View style={[styles.hello, { backgroundColor: selColors.bg }]}>
              <Text variant="label">{(t.suggestions[picked!] ?? "").split("|")[0]}</Text>
            </View>
            <Button
              label={t.coaches.start}
              style={{ backgroundColor: selColors.strong }}
              onPress={() => router.navigate("/coach")}
            />
          </View>
        ) : null}
      </Screen>
    </Screen>
  );
}

export default function CoachesScreen() {
  return (
    <RequireAccount>
      <Coaches />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  strong: { fontFamily: "Inter_600SemiBold" },
  row: { flexDirection: "row", alignItems: "center", gap: 12 },
  start: { borderWidth: 1, borderLeftWidth: 5, borderRadius: 18, padding: 16, gap: 10 },
  hello: { padding: 12, borderRadius: radius.inner },
});
