import { ApiError } from "@forma/shared/api";
import { messages } from "@forma/shared/i18n";
import { Redirect, useRouter } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, StyleSheet } from "react-native";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { useAuth } from "../src/lib/auth";

const t = messages.tr;

/** A plain sign-in so the shell can be used; M1 brings the full MobileLogin / signup / onboarding. */
export default function Login() {
  const router = useRouter();
  const { status, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (status === "ready") return <Redirect href="/" />;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (e) {
      setError(e instanceof ApiError && e.status < 500 ? t.mobile.loginFailed : t.mobile.network);
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen edges={["top", "bottom"]} padded={false} scroll={false}>
        <Header title={t.auth.login} onBack={() => router.back()} backLabel={t.mobile.back} />
        <Screen edges={[]}>
          <Text variant="title">{t.auth.loginTitle}</Text>
          <Text tone="secondary">{t.auth.loginLead}</Text>
          <Field
            label={t.auth.email}
            value={email}
            onChangeText={setEmail}
            autoCapitalize="none"
            autoComplete="email"
            keyboardType="email-address"
            textContentType="emailAddress"
          />
          <Field
            label={t.auth.password}
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoComplete="current-password"
            textContentType="password"
            error={error}
            onSubmitEditing={submit}
          />
          <Button
            label={t.auth.login}
            size="lg"
            loading={busy}
            disabled={!email || !password}
            onPress={submit}
          />
        </Screen>
      </Screen>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({ fill: { flex: 1 } });
