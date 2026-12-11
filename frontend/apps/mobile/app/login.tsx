import { ApiError } from "@forma/shared/api";
import { errorText, isEmail } from "@forma/shared/domain";
import { Redirect, useRouter } from "expo-router";
import { useState } from "react";

import { AuthScreen, LinkRow } from "../src/components/AuthScreen";
import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Notice, PasswordField } from "../src/components/Form";
import { useAuth, useT } from "../src/lib/auth";

/** MobileLogin (AuthFlow, start=login). */
export default function Login() {
  const t = useT();
  const router = useRouter();
  const { status, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (status === "ready") return <Redirect href="/" />;

  const submit = async () => {
    setTouched(true);
    if (!isEmail(email) || !password) return;
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 401
          ? t.auth.wrongLogin
          : e instanceof ApiError
            ? errorText(e, t.states.errorBody)
            : t.mobile.network,
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthScreen title={t.auth.loginTitle} lead={t.auth.loginLead} onBack={() => router.back()}>
      {error ? <Notice>{error}</Notice> : null}
      <Field
        label={t.auth.email}
        value={email}
        onChangeText={setEmail}
        onBlur={() => setTouched(true)}
        error={touched && !isEmail(email) ? t.auth.invalidEmail : null}
        autoCapitalize="none"
        autoComplete="email"
        keyboardType="email-address"
        textContentType="emailAddress"
      />
      <PasswordField
        label={t.auth.password}
        value={password}
        onChangeText={setPassword}
        autoComplete="current-password"
        textContentType="password"
        onSubmitEditing={submit}
      />
      <LinkRow link={t.auth.forgot} onPress={() => router.push("/forgot-password")} />
      <Button label={t.auth.login} size="lg" loading={busy} onPress={submit} />
      <LinkRow text={t.auth.noAccount} link={t.auth.signup} onPress={() => router.replace("/signup")} />
    </AuthScreen>
  );
}
