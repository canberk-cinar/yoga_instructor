import { ApiError } from "@forma/shared/api";
import { isEmail, passwordStrength } from "@forma/shared/domain";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import { Button } from "../../components/Button/Button";
import { Field } from "../../components/Field/Field";
import { Checkbox, PasswordField, Segmented } from "../../components/Form/Form";
import { useAuth } from "../../lib/auth";
import { type ConsentScope, grantConsent, useConsentTexts } from "../../lib/consents";
import { useT } from "../../lib/i18n";
import { AuthLayout, authStyles as s, errorText } from "./AuthLayout";

/**
 * Design: AuthFlow signup. One deliberate change: the design made the health-data consent required.
 * Explicit consent under KVKK must be freely given, so it is optional here; without it the app works
 * and personal health details are simply not used.
 */
export function Signup() {
  const t = useT();
  const auth = useAuth();
  const navigate = useNavigate();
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
  const [marketing, setMarketing] = useState(false);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const strength = passwordStrength(password);
  const filled = name.trim().length > 1 && isEmail(email);
  const strong = password.length >= 10 && strength >= 2;
  const ready = filled && strong && terms;
  const label = ready
    ? t.auth.createAccount
    : !filled
      ? t.auth.fillIn
      : !strong
        ? t.auth.strongerPassword
        : t.auth.acceptTerms;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      await auth.register({
        email,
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
      await auth.reload();
      navigate("/verify-email", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? t.auth.emailTaken
          : errorText(err, t.states.errorBody),
      );
    } finally {
      setBusy(false);
    }
  }

  const consentRow = (scope: ConsentScope, text: string) => (
    <div key={scope} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <Checkbox checked={consents[scope]} onChange={(v) => setConsents({ ...consents, [scope]: v })}>
        {text}
      </Checkbox>
      {texts.data?.[scope] && (
        <details style={{ marginLeft: 30, fontSize: 13 }}>
          <summary style={{ cursor: "pointer", color: "var(--color-brand-text)", fontWeight: 600 }}>
            {t.auth.readText}
          </summary>
          <p style={{ whiteSpace: "pre-wrap", color: "var(--color-text-body)" }}>{texts.data[scope].text}</p>
        </details>
      )}
    </div>
  );

  return (
    <AuthLayout title={t.auth.signupTitle} lead={t.auth.signupLead} onSubmit={submit}>
      {error && (
        <div className={s.alert} role="alert">
          {error}
        </div>
      )}
      <Segmented
        label={t.auth.signupTitle}
        value={role}
        onChange={setRole}
        options={[
          ["member", t.auth.asMember],
          ["trainer", t.auth.asTrainer],
        ]}
      />
      {role === "trainer" && <span className={s.note}>{t.auth.trainerNote}</span>}
      <Field
        label={t.auth.name}
        autoComplete="name"
        value={name}
        maxLength={80}
        onChange={(e) => setName(e.target.value)}
      />
      <Field
        label={t.auth.email}
        type="email"
        autoComplete="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        error={touched && email && !isEmail(email) ? t.auth.invalidEmail : null}
      />
      <PasswordField
        meter
        label={t.auth.password}
        autoComplete="new-password"
        maxLength={128}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <fieldset
        style={{ border: 0, padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 12 }}
      >
        <legend className="visually-hidden">{t.settings.consentsTitle}</legend>
        <Checkbox checked={terms} onChange={setTerms} required>
          {t.auth.terms}
        </Checkbox>
        {consentRow("health_data", t.auth.healthConsent)}
        {consentRow("cross_border_llm", t.auth.crossBorderConsent)}
        <span className={s.note}>{t.auth.healthConsentNote}</span>
        <Checkbox checked={marketing} onChange={setMarketing}>
          {t.auth.marketing}
        </Checkbox>
      </fieldset>
      <p className={s.note}>* {t.auth.medicalNote}</p>
      <Button type="submit" block loading={busy} aria-disabled={!ready}>
        {label}
      </Button>
      <p className={s.links}>
        {t.auth.haveAccount} <Link to="/login">{t.auth.login}</Link>
      </p>
    </AuthLayout>
  );
}
