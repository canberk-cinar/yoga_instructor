import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Notice, Segmented } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { type ThemePreference, useTheme } from "../theme";

export function ProfileSection() {
  const t = useT();
  const router = useRouter();
  const { setPreference } = useTheme();
  const { me, setMe, canTrain, mode } = useAuth();
  const [form, setForm] = useState({
    display_name: me!.user.display_name ?? "",
    phone: me!.profile.phone ?? "",
    city: me!.profile.city ?? "",
    locale: me!.profile.locale as "tr" | "en",
    units: me!.profile.units as "metric" | "imperial",
    theme: me!.profile.theme as ThemePreference,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  // The theme previews as it is picked; leaving without saving puts the account's theme back.
  const accountTheme = useRef(me!.profile.theme);
  const savedTheme = me!.profile.theme;
  useEffect(() => {
    accountTheme.current = savedTheme;
  }, [savedTheme]);
  useEffect(() => {
    const theme = accountTheme;
    return () =>
      setPreference(theme.current === "light" || theme.current === "dark" ? theme.current : "system");
  }, [setPreference]);

  const save = async () => {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      setMe(
        await unwrap(
          api.PATCH("/api/v1/me/profile", {
            body: {
              ...(form.display_name.trim().length >= 2 ? { display_name: form.display_name.trim() } : {}),
              phone: form.phone.trim() || null,
              city: form.city.trim() || null,
              locale: form.locale,
              units: form.units,
              theme: form.theme,
            },
          }),
        ),
      );
      setSaved(true);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Card>
        {error ? <Notice>{error}</Notice> : null}
        {saved ? <Notice tone="ok">{t.settings.saved}</Notice> : null}
        <Field
          label={t.settings.name}
          value={form.display_name}
          maxLength={80}
          onChangeText={(v) => setForm({ ...form, display_name: v })}
        />
        <Field
          label={t.settings.email}
          value={me!.user.email}
          editable={false}
          hint={t.settings.emailLocked}
        />
        <Field
          label={t.settings.phone}
          value={form.phone}
          maxLength={32}
          keyboardType="phone-pad"
          onChangeText={(v) => setForm({ ...form, phone: v })}
        />
        <Field
          label={t.settings.city}
          value={form.city}
          maxLength={80}
          onChangeText={(v) => setForm({ ...form, city: v })}
        />
        <View style={styles.group}>
          <Text variant="label" tone="body">
            {t.settings.language}
          </Text>
          <Segmented
            label={t.settings.language}
            value={form.locale}
            onChange={(v) => setForm({ ...form, locale: v })}
            options={[
              ["tr", "Türkçe"],
              ["en", "English"],
            ]}
          />
        </View>
        <View style={styles.group}>
          <Text variant="label" tone="body">
            {t.settings.units}
          </Text>
          <Segmented
            label={t.settings.units}
            value={form.units}
            onChange={(v) => setForm({ ...form, units: v })}
            options={[
              ["metric", t.settings.unitMetric],
              ["imperial", t.settings.unitImperial],
            ]}
          />
        </View>
        <View style={styles.group}>
          <Text variant="label" tone="body">
            {t.settings.theme}
          </Text>
          <Segmented
            label={t.settings.theme}
            value={form.theme}
            onChange={(v) => {
              setForm({ ...form, theme: v });
              setPreference(v); // preview at once; saved with the form
            }}
            options={[
              ["system", t.settings.themeSystem],
              ["light", t.settings.themeLight],
              ["dark", t.settings.themeDark],
            ]}
          />
        </View>
        <Button label={t.settings.save} loading={busy} onPress={save} />
      </Card>
      <Card>
        <Text variant="h3">{t.settings.modeTitle}</Text>
        <Text variant="label" tone="secondary">
          {t.settings.modeLead}
        </Text>
        <Button
          label={
            canTrain ? (mode === "trainer" ? t.mobile.toMember : t.mobile.toTrainer) : t.mobile.profileTitle
          }
          variant="secondary"
          onPress={() => router.push("/profile")}
        />
      </Card>
    </>
  );
}

const styles = StyleSheet.create({ group: { gap: 6 } });
