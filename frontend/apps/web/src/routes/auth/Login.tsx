import { ApiError } from "@forma/shared/api";
import { isEmail } from "@forma/shared/domain";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { Button } from "../../components/Button/Button";
import { Field } from "../../components/Field/Field";
import { PasswordField } from "../../components/Form/Form";
import { useToast } from "../../components/Toast/Toast";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { AuthLayout, authStyles as s, errorText } from "./AuthLayout";

export function Login() {
  const t = useT();
  const auth = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const emailError = touched && !isEmail(email) ? t.auth.invalidEmail : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!isEmail(email) || !password) return;
    setBusy(true);
    setError(null);
    try {
      if (await auth.login(email, password)) toast(t.auth.restored);
      navigate(params.get("next") || "/", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? t.auth.wrongLogin
          : errorText(err, t.states.errorBody),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout title={t.auth.loginTitle} lead={t.auth.loginLead} onSubmit={submit}>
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
        onBlur={() => setTouched(true)}
        error={emailError}
      />
      <PasswordField
        label={t.auth.password}
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <Link to="/forgot-password" style={{ alignSelf: "flex-end", fontSize: 14 }}>
        {t.auth.forgot}
      </Link>
      <Button type="submit" block loading={busy}>
        {t.auth.login}
      </Button>
      <p className={s.links}>
        {t.auth.noAccount} <Link to="/signup">{t.auth.signup}</Link>
      </p>
    </AuthLayout>
  );
}
