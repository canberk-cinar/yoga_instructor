import { ApiError } from "@forma/shared/api";
import { errorText, isEmail, passwordStrength } from "@forma/shared/domain";
import { Redirect, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { AuthScreen, LinkRow } from "../src/components/AuthScreen";
import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Checkbox, Notice, PasswordField, Segmented } from "../src/components/Form";
import { Text } from "../src/components/Text";
import { useAuth, useT } from "../src/lib/auth";
import { type ConsentScope, grantConsent, useConsentTexts } from "../src/lib/consents";

/**
 * MobileSignup (AuthFlow, start=signup). As on the web, the health-data consent is optional:
 * explicit consent under KVKK must be freely given; without it personal health details are not used.
 */
export default function Signup() {
  const t = useT();
  const router = useRouter();
  const { status, register, reload } = useAuth();
  const texts = useConsentTexts();
  const [role, setRole] = useState<"member" | "trainer">("member");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [consents, setConsents] = useState<Record<ConsentScope, boolean>>({
    health_data: false,
    cross_border_llm: false,
  });
  const [open, setOpen] = useState<ConsentScope | null>(null);
  const [marketing, setMarketing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (status === "ready") return <Redirect href="/" />;

  const filled = name.trim().length > 1 && isEmail(email);
  const strong = password.length >= 10 && passwordStrength(password) >= 2;
  const ready = filled && strong && terms;
  const label = ready
    ? t.auth.createAccount
    : !filled
      ? t.auth.fillIn
      : !strong
        ? t.auth.strongerPassword
        : t.auth.acceptTerms;

  const submit = async () => {
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      await register({
        email: email.trim(),
        password,
        accept_terms: true,
        display_name: name.trim(),
        signup_intent: role,
        marketing_opt_in: marketing,
      });
      for (const scope of ["health_data", "cross_border_llm"] as const) {
        const text = texts.data?.[scope];
        if (consents[scope] && text) await grantConsent(text);
      }
      await reload(); // health_processing_allowed changes with the consents
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? t.auth.emailTaken
          : e instanceof ApiError
            ? errorText(e, t.states.errorBody)
            : t.mobile.network,
      );
    } finally {
      setBusy(false);
    }
  };

  const consentRow = (scope: ConsentScope, text: string) => (
    <View key={scope} style={styles.gap4}>
      <Checkbox checked={consents[scope]} onChange={(v) => setConsents({ ...consents, [scope]: v })}>
        {text}
      </Checkbox>
      {texts.data?.[scope] ? (
        <View style={styles.indent}>
          <Pressable
            onPress={() => setOpen(open === scope ? null : scope)}
            accessibilityRole="button"
            accessibilityState={{ expanded: open === scope }}
            style={styles.read}
          >
            <Text variant="label" tone="brand">
              {t.auth.readText}
            </Text>
          </Pressable>
          {open === scope ? (
            <Text variant="label" tone="body">
              {texts.data[scope].text}
            </Text>
          ) : null}
        </View>
      ) : null}
    </View>
  );

  return (
    <AuthScreen title={t.auth.signupTitle} lead={t.auth.signupLead} onBack={() => router.back()}>
      {error ? <Notice>{error}</Notice> : null}
      <Segmented
        label={t.auth.signupTitle}
        value={role}
        onChange={setRole}
        options={[
          ["member", t.auth.asMember],
          ["trainer", t.auth.asTrainer],
        ]}
      />
      {role === "trainer" ? (
        <Text variant="label" tone="secondary">
          {t.auth.trainerNote}
        </Text>
      ) : null}
      <Field label={t.auth.name} value={name} onChangeText={setName} maxLength={80} autoComplete="name" />
      <Field
        label={t.auth.email}
        value={email}
        onChangeText={setEmail}
        error={email && !isEmail(email) ? t.auth.invalidEmail : null}
        autoCapitalize="none"
        autoComplete="email"
        keyboardType="email-address"
      />
      <PasswordField
        meter
        label={t.auth.password}
        value={password}
        onChangeText={setPassword}
        maxLength={128}
        autoComplete="new-password"
        textContentType="newPassword"
      />
      <Checkbox checked={terms} onChange={setTerms} required>
        {t.auth.terms}
      </Checkbox>
      {consentRow("health_data", t.auth.healthConsent)}
      {consentRow("cross_border_llm", t.auth.crossBorderConsent)}
      <Text variant="small" tone="secondary">
        {t.auth.healthConsentNote}
      </Text>
      <Checkbox checked={marketing} onChange={setMarketing}>
        {t.auth.marketing}
      </Checkbox>
      <Text variant="small" tone="secondary">
        * {t.auth.medicalNote}
      </Text>
      <Button label={label} size="lg" loading={busy} disabled={!ready} onPress={submit} />
      <LinkRow text={t.auth.haveAccount} link={t.auth.login} onPress={() => router.replace("/login")} />
    </AuthScreen>
  );
}

const styles = StyleSheet.create({
  gap4: { gap: 4 },
  indent: { marginLeft: 32, gap: 6 },
  read: { minHeight: 32, justifyContent: "center", alignSelf: "flex-start" },
});
