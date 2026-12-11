import { unwrap } from "@forma/shared/api";
import { errorText, passwordStrength } from "@forma/shared/domain";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";

import { AuthScreen } from "../src/components/AuthScreen";
import { Button } from "../src/components/Button";
import { Notice, PasswordField } from "../src/components/Form";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";

/** Opened from the reset link (forma://reset-password?token=…); the server signs out every device. */
export default function ResetPassword() {
  const t = useT();
  const router = useRouter();
  const { token = "" } = useLocalSearchParams<{ token?: string }>();
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(token.length < 20 ? t.auth.missingToken : null);
  const ok = password.length >= 10 && passwordStrength(password) >= 2;

  const submit = async () => {
    if (!ok || token.length < 20) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/password/reset", { body: { token, password } }));
      setDone(true);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <AuthScreen title={t.auth.passwordUpdated} lead={t.auth.passwordUpdatedLead}>
        <Button label={t.auth.login} size="lg" onPress={() => router.replace("/login")} />
      </AuthScreen>
    );
  }
  return (
    <AuthScreen title={t.auth.resetTitle} onBack={() => router.replace("/login")}>
      {error ? <Notice>{error}</Notice> : null}
      <PasswordField
        meter
        label={t.auth.newPassword}
        value={password}
        onChangeText={setPassword}
        maxLength={128}
        autoComplete="new-password"
        textContentType="newPassword"
      />
      <Button
        label={t.auth.updatePassword}
        size="lg"
        loading={busy}
        disabled={!ok || token.length < 20}
        onPress={submit}
      />
    </AuthScreen>
  );
}
