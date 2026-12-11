import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";

import { Notice, SwitchRow } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { type ConsentScope, grantConsent, useConsentTexts } from "../lib/consents";
import { dateTr } from "./sections";

/** MobileSettingsPrivacy: KVKK consents (grant quotes the text shown; withdrawal asks first). */
export function PrivacySection() {
  const t = useT();
  const { me, setMe, reload } = useAuth();
  const texts = useConsentTexts();
  const qc = useQueryClient();
  const consents = useQuery({
    queryKey: ["consents"],
    queryFn: () => unwrap(api.GET("/api/v1/me/consents")),
  });
  const history = useQuery({
    queryKey: ["consent-history"],
    queryFn: () => unwrap(api.GET("/api/v1/me/consents/history")),
  });
  const [error, setError] = useState<string | null>(null);

  const set = async (scope: ConsentScope, on: boolean) => {
    setError(null);
    try {
      if (on) {
        const text = texts.data?.[scope];
        if (!text) return;
        await grantConsent(text);
      } else {
        if (!(await confirm(t.settings.withdrawConfirm, t.mobile.confirm, t.settings.cancel))) return;
        await unwrap(api.DELETE("/api/v1/me/consents/{scope}", { params: { path: { scope } } }));
      }
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["consents"] }),
        qc.invalidateQueries({ queryKey: ["consent-history"] }),
        reload(),
      ]);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  const setMarketing = async (on: boolean) => {
    setError(null);
    try {
      setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { marketing_opt_in: on } })));
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  const rows: Array<[ConsentScope, string, string]> = [
    ["health_data", t.settings.healthTitle, t.settings.healthDesc],
    ["cross_border_llm", t.settings.crossTitle, t.settings.crossDesc],
  ];
  return (
    <>
      <Notice tone="info">{t.auth.medicalNote}</Notice>
      <Card>
        <Text variant="h3">{t.settings.consentsTitle}</Text>
        <Text variant="label" tone="secondary">
          {t.settings.consentsLead}
        </Text>
        {error ? <Notice>{error}</Notice> : null}
        {consents.isPending ? (
          <StateScreen kind="loading" />
        ) : consents.isError ? (
          <StateScreen kind="error" onAction={() => void consents.refetch()} />
        ) : (
          <View>
            {rows.map(([scope, title, desc]) => {
              const active = consents.data?.scopes[scope] as { granted_at?: string } | undefined;
              return (
                <SwitchRow
                  key={scope}
                  label={title}
                  hint={desc}
                  meta={
                    active?.granted_at
                      ? fill(t.settings.givenOn, { date: dateTr(active.granted_at) })
                      : t.settings.notGiven
                  }
                  value={!!active}
                  onChange={(v) => void set(scope, v)}
                />
              );
            })}
            <SwitchRow
              label={t.settings.marketingTitle}
              hint={t.settings.marketingDesc}
              value={me!.profile.marketing_opt_in}
              onChange={(v) => void setMarketing(v)}
            />
          </View>
        )}
        <Text variant="small" tone="secondary">
          {t.settings.bothNeeded}
        </Text>
      </Card>
      {history.data?.length ? (
        <Card>
          <Text variant="h3">{t.settings.history}</Text>
          {history.data.slice(0, 10).map((h, i) => (
            <Text key={`${h.scope}-${h.granted_at}-${i}`} variant="label" tone="body">
              {dateTr(h.withdrawn_at ?? h.granted_at)} ·{" "}
              {h.scope === "health_data" ? t.settings.healthTitle : t.settings.crossTitle}:{" "}
              {h.withdrawn_at ? t.settings.withdrawn : t.settings.granted}
            </Text>
          ))}
        </Card>
      ) : null}
    </>
  );
}
