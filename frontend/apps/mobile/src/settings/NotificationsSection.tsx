import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Notice, SwitchRow } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { useCatalog } from "../lib/catalog";

/** One card per topic with a switch per channel (the web's matrix does not fit a phone). */
export function NotificationsSection() {
  const t = useT();
  const { me, setMe } = useAuth();
  const catalog = useCatalog();
  const [error, setError] = useState<string | null>(null);
  if (catalog.isPending) return <StateScreen kind="loading" compact />;
  if (catalog.isError) return <StateScreen kind="error" compact onAction={() => void catalog.refetch()} />;
  const c = catalog.data;
  const state = me!.profile.notifications;
  const locked = new Set(c.locked_notifications);
  const channel: Record<string, string> = {
    push: t.settings.channelPush,
    mail: t.settings.channelMail,
    sms: t.settings.channelSms,
  };

  const flip = async (key: string, value: boolean) => {
    setError(null);
    try {
      setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { notifications: { [key]: value } } })));
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  return (
    <>
      {error ? <Notice>{error}</Notice> : null}
      {Object.entries(c.notification_topics).map(([topic, o]) => (
        <Card key={topic}>
          <Text variant="h3">{o.tr}</Text>
          {o.hint ? (
            <Text variant="label" tone="secondary">
              {o.hint}
            </Text>
          ) : null}
          <View>
            {c.notification_channels.map((ch) => {
              const key = `${topic}|${ch}`;
              const isLocked = locked.has(key);
              return (
                <SwitchRow
                  key={ch}
                  label={channel[ch] ?? ch}
                  a11yLabel={`${o.tr} · ${channel[ch] ?? ch}`}
                  value={isLocked || !!state[key]}
                  disabled={isLocked}
                  onChange={(v) => void flip(key, v)}
                />
              );
            })}
          </View>
        </Card>
      ))}
      <Text variant="label" tone="secondary" style={styles.center}>
        {t.settings.notifLead}
      </Text>
    </>
  );
}

const styles = StyleSheet.create({ center: { textAlign: "center" } });
