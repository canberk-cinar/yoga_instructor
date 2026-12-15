import { ApiError, unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useRouter } from "expo-router";
import { useState } from "react";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Notice } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useAuth, useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { shareJson } from "../lib/share";

/** Export (KVKK access right), delete health data, delete the account (type SİL to confirm). */
export function DataSection() {
  const t = useT();
  const router = useRouter();
  const { me, reload, logout } = useAuth();
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [typed, setTyped] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const confirmed = typed.trim().toLocaleUpperCase("tr") === "SİL";

  const exportData = async () => {
    setError(null);
    setMsg(null);
    try {
      await shareJson("forma-verilerim.json", await unwrap(api.GET("/api/v1/me/export")));
      setMsg(t.mobile.exportReady);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  const deleteHealth = async () => {
    if (!(await confirm(t.settings.withdrawConfirm, t.mobile.confirm, t.settings.cancel))) return;
    setError(null);
    try {
      await unwrap(api.DELETE("/api/v1/me/consents/{scope}", { params: { path: { scope: "health_data" } } }));
      await reload();
      setMsg(t.settings.deleteHealthDone);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  const eraseNow = async () => {
    if (!confirmed || !password) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/me/erase-now", { body: { password } }));
      await logout();
      router.replace("/welcome");
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 401 ? t.auth.wrongLogin : errorText(e, t.states.errorBody),
      );
      setBusy(false);
    }
  };

  const deleteAccount = async () => {
    if (!confirmed) return;
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.DELETE("/api/v1/me", {});
      if (!response.ok) throw new Error(String(response.status));
      await logout();
      router.replace("/welcome");
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
      setBusy(false);
    }
  };

  return (
    <>
      <Card>
        <Text variant="h3">{t.settings.data}</Text>
        <Text variant="label" tone="secondary">
          {t.settings.dataLead}
        </Text>
        {error ? <Notice>{error}</Notice> : null}
        {msg ? <Notice tone="ok">{msg}</Notice> : null}
        <Button label={t.settings.export} variant="secondary" onPress={() => void exportData()} />
        <Button
          label={t.settings.deleteHealth}
          variant="secondary"
          disabled={!me!.health_processing_allowed && !me!.profile.pain_areas.length}
          onPress={() => void deleteHealth()}
        />
      </Card>
      <Card>
        <Text variant="h3">{t.settings.deleteTitle}</Text>
        <Text variant="label" tone="body">
          {t.settings.deleteLead}
        </Text>
        {!deleting ? (
          <Button label={t.settings.deleteAsk} variant="secondary" onPress={() => setDeleting(true)} />
        ) : (
          <>
            <Field
              label={t.settings.deleteType}
              value={typed}
              onChangeText={setTyped}
              autoCapitalize="characters"
              autoCorrect={false}
            />
            <Field
              label={t.settings.deleteNowPassword}
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoCapitalize="none"
              autoCorrect={false}
            />
            <Button
              label={t.settings.deleteConfirm}
              disabled={!confirmed}
              loading={busy}
              onPress={() => void deleteAccount()}
            />
            <Button
              label={t.settings.deleteNow}
              variant="secondary"
              disabled={!confirmed || !password}
              loading={busy}
              onPress={() => void eraseNow()}
            />
            <Button
              label={t.settings.cancel}
              variant="ghost"
              onPress={() => {
                setDeleting(false);
                setTyped("");
                setPassword("");
              }}
            />
          </>
        )}
      </Card>
    </>
  );
}
