import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Notice, PasswordField } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useTheme } from "../theme";
import { dateTr } from "./sections";

/** Password change (signs out other devices) and the list of active sessions. */
export function SecuritySection() {
  const t = useT();
  const { c } = useTheme();
  const qc = useQueryClient();
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => unwrap(api.GET("/api/v1/me/sessions")),
  });
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const change = async () => {
    if (!current || next.length < 10) return;
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await unwrap(
        api.POST("/api/v1/me/password", { body: { current_password: current, new_password: next } }),
      );
      setDone(true);
      setCurrent("");
      setNext("");
      await qc.invalidateQueries({ queryKey: ["sessions"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  const end = async (id: string) => {
    setError(null);
    try {
      await unwrap(api.DELETE("/api/v1/me/sessions/{session_id}", { params: { path: { session_id: id } } }));
      await qc.invalidateQueries({ queryKey: ["sessions"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  return (
    <>
      <Card>
        <Text variant="h3">{t.settings.passwordTitle}</Text>
        {error ? <Notice>{error}</Notice> : null}
        {done ? <Notice tone="ok">{t.settings.passwordChanged}</Notice> : null}
        <PasswordField
          label={t.settings.currentPassword}
          value={current}
          onChangeText={setCurrent}
          autoComplete="current-password"
        />
        <PasswordField
          meter
          label={t.auth.newPassword}
          value={next}
          onChangeText={setNext}
          maxLength={128}
          autoComplete="new-password"
        />
        <Button
          label={t.settings.changePassword}
          loading={busy}
          disabled={!current || next.length < 10}
          onPress={() => void change()}
        />
      </Card>
      <Card>
        <Text variant="h3">{t.settings.sessionsTitle}</Text>
        {sessions.isPending ? <StateScreen kind="loading" /> : null}
        {sessions.isError ? <StateScreen kind="error" onAction={() => void sessions.refetch()} /> : null}
        {sessions.data?.map((x, i) => (
          <View
            key={x.session_id}
            style={[styles.row, i > 0 ? { borderTopWidth: 1, borderTopColor: c.line } : null]}
          >
            <View style={styles.fill}>
              <Text variant="bodyStrong" numberOfLines={1}>
                {x.device ?? t.settings.unknownDevice}
              </Text>
              <Text variant="small" tone="secondary">
                {x.current
                  ? t.settings.thisDevice
                  : fill(t.settings.lastActive, { date: dateTr(x.last_active_at) })}
              </Text>
            </View>
            {!x.current ? (
              <Button
                label={t.settings.endSession}
                variant="secondary"
                onPress={() => void end(x.session_id)}
              />
            ) : null}
          </View>
        ))}
      </Card>
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 },
});
