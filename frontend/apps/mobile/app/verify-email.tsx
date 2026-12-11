import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { Redirect, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { StyleSheet, View } from "react-native";

import { AuthScreen, LinkRow } from "../src/components/AuthScreen";
import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Notice } from "../src/components/Form";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";

const COOLDOWN = 60;

/** AuthFlow "verify": the 6-digit code sent at registration (resend after a minute). */
export default function VerifyEmail() {
  const t = useT();
  const router = useRouter();
  const { status, me, reload, logout } = useAuth();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [wait, setWait] = useState(COOLDOWN);

  useEffect(() => {
    if (wait <= 0) return;
    const id = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);

  if (status === "anonymous") return <Redirect href="/welcome" />;
  if (me?.user.email_verified) return <Redirect href="/" />;

  const submit = async () => {
    if (!/^\d{6}$/.test(code)) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/verify-email", { body: { code } }));
      await reload();
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/verify-email/resend", {}));
      setInfo(t.auth.resent);
      setWait(COOLDOWN);
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };

  return (
    <AuthScreen title={t.auth.verifyTitle} lead={fill(t.auth.verifyLead, { email: me?.user.email ?? "" })}>
      {error ? <Notice>{error}</Notice> : null}
      {info ? <Notice tone="ok">{info}</Notice> : null}
      <Field
        label={t.auth.code}
        value={code}
        onChangeText={(v) => setCode(v.replace(/\D/g, "").slice(0, 6))}
        keyboardType="number-pad"
        autoComplete="one-time-code"
        textContentType="oneTimeCode"
        maxLength={6}
        onSubmitEditing={submit}
      />
      <Button label={t.auth.verify} size="lg" loading={busy} disabled={code.length !== 6} onPress={submit} />
      <View style={styles.center}>
        {wait > 0 ? (
          <Text tone="secondary">
            {t.auth.noCode} {fill(t.auth.resendIn, { s: wait })}
          </Text>
        ) : (
          <LinkRow text={t.auth.noCode} link={t.auth.resend} onPress={resend} />
        )}
      </View>
      <Button
        label={t.auth.otherAccount}
        variant="ghost"
        onPress={async () => {
          await logout();
          router.replace("/login");
        }}
      />
    </AuthScreen>
  );
}

const styles = StyleSheet.create({ center: { alignItems: "center" } });
