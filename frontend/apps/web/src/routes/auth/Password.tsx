import { unwrap } from "@forma/shared/api";
import { isEmail, passwordStrength } from "@forma/shared/domain";
import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Field } from "../../components/Field/Field";
import { PasswordField } from "../../components/Form/Form";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { AuthLayout, authStyles as s, errorText } from "./AuthLayout";

export function ForgotPassword() {
  const t = useT();
  const [email, setEmail] = useState("");
  const [touched, setTouched] = useState(false);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!isEmail(email)) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/password/forgot", { body: { email } }));
      setSent(true);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <AuthLayout title={t.auth.sentTitle} lead={t.auth.sentLead}>
        <p className={s.note}>{t.auth.sentPrivacy}</p>
        <ButtonLink to="/login" block>
          {t.auth.backToLogin}
        </ButtonLink>
      </AuthLayout>
    );
  }
  return (
    <AuthLayout title={t.auth.resetTitle} lead={t.auth.resetLead} onSubmit={submit}>
      {error && (
        <div className={s.alert} role="alert">
          {error}
        </div>
      )}
      <Field
        label={t.auth.email}
        type="email"
        autoComplete="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        error={touched && !isEmail(email) ? t.auth.invalidEmail : null}
      />
      <Button type="submit" block loading={busy}>
        {t.auth.sendLink}
      </Button>
      <Link to="/login" className={s.links}>
        ← {t.auth.backToLogin}
      </Link>
    </AuthLayout>
  );
}

export function ResetPassword() {
  const t = useT();
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(token.length < 20 ? t.auth.missingToken : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (password.length < 10 || passwordStrength(password) < 2) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/password/reset", { body: { token, password } }));
      setDone(true);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthLayout title={t.auth.passwordUpdated} lead={t.auth.passwordUpdatedLead}>
        <ButtonLink to="/login" block>
          {t.auth.login}
        </ButtonLink>
      </AuthLayout>
    );
  }
  return (
    <AuthLayout title={t.auth.resetTitle} onSubmit={submit}>
      {error && (
        <div className={s.alert} role="alert">
          {error}
        </div>
      )}
      <PasswordField
        meter
        label={t.auth.newPassword}
        autoComplete="new-password"
        maxLength={128}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <Button type="submit" block loading={busy} disabled={token.length < 20}>
        {t.auth.updatePassword}
      </Button>
      <Link to="/forgot-password" className={s.links}>
        {t.auth.sendLink}
      </Link>
    </AuthLayout>
  );
}
