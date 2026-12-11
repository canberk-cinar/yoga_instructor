import { unwrap } from "@forma/shared/api";
import { errorText, isEmail } from "@forma/shared/domain";
import { useRouter } from "expo-router";
import { useState } from "react";

import { AuthScreen } from "../src/components/AuthScreen";
import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Notice } from "../src/components/Form";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";

/** AuthFlow "forgot": asks for a reset link. The answer never says whether the address has an account. */
export default function ForgotPassword() {
  const t = useT();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [touched, setTouched] = useState(false);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setTouched(true);
    if (!isEmail(email)) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/password/forgot", { body: { email: email.trim() } }));
      setSent(true);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <AuthScreen title={t.auth.sentTitle} lead={t.auth.sentLead} onBack={() => router.back()}>
        <Text variant="label" tone="secondary">
          {t.auth.sentPrivacy}
        </Text>
        <Button label={t.auth.backToLogin} size="lg" onPress={() => router.replace("/login")} />
      </AuthScreen>
    );
  }
  return (
    <AuthScreen title={t.auth.resetTitle} lead={t.auth.resetLead} onBack={() => router.back()}>
      {error ? <Notice>{error}</Notice> : null}
      <Field
        label={t.auth.email}
        value={email}
        onChangeText={setEmail}
        error={touched && !isEmail(email) ? t.auth.invalidEmail : null}
        autoCapitalize="none"
        autoComplete="email"
        keyboardType="email-address"
        onSubmitEditing={submit}
      />
      <Button label={t.auth.sendLink} size="lg" loading={busy} onPress={submit} />
    </AuthScreen>
  );
}
