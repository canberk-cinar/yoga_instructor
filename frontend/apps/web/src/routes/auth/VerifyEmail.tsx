import { fill } from "@forma/shared/i18n";
import { unwrap } from "@forma/shared/api";
import { type FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { Button } from "../../components/Button/Button";
import { Field } from "../../components/Field/Field";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { AuthLayout, authStyles as s, errorText } from "./AuthLayout";

const COOLDOWN = 60;

export function VerifyEmail() {
  const t = useT();
  const auth = useAuth();
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [wait, setWait] = useState(COOLDOWN); // a code was just sent at registration

  useEffect(() => {
    if (wait <= 0) return;
    const id = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!/^\d{6}$/.test(code)) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/verify-email", { body: { code } }));
      await auth.reload();
      navigate("/onboarding", { replace: true });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/auth/verify-email/resend", {}));
      setInfo(t.auth.resent);
      setWait(COOLDOWN);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  return (
    <AuthLayout
      title={t.auth.verifyTitle}
      lead={fill(t.auth.verifyLead, { email: auth.me?.user.email ?? "" })}
      onSubmit={submit}
    >
      {error && (
        <div className={s.alert} role="alert">
          {error}
        </div>
      )}
      {info && (
        <div className={s.ok} role="status">
          {info}
        </div>
      )}
      <Field
        label={t.auth.code}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="\d{6}"
        maxLength={6}
        value={code}
        onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
        style={{ fontSize: 24, letterSpacing: "0.4em", textAlign: "center" }}
      />
      <Button type="submit" block loading={busy} disabled={code.length !== 6}>
        {t.auth.verify}
      </Button>
      <p className={s.links}>
        {t.auth.noCode}{" "}
        {wait > 0 ? (
          <span>{fill(t.auth.resendIn, { s: wait })}</span>
        ) : (
          <Button variant="ghost" size="small" onClick={resend}>
            {t.auth.resend}
          </Button>
        )}
      </p>
      <Button variant="ghost" size="small" onClick={() => void auth.logout().then(() => navigate("/login"))}>
        {t.auth.otherAccount}
      </Button>
    </AuthLayout>
  );
}
