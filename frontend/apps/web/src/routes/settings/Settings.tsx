import { ApiError, unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { NavLink, useNavigate, useParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Field } from "../../components/Field/Field";
import { PasswordField, Segmented, Switch } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { applyTheme, useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { type ConsentScope, grantConsent, useConsentTexts } from "../../lib/consents";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";
import s from "./Settings.module.css";

const SECTIONS = [
  ["profile", "P", "var(--cat-yoga-bg)", "var(--cat-yoga-text)"],
  ["notifications", "B", "var(--cat-cardio-bg)", "var(--cat-cardio-text)"],
  ["privacy", "G", "var(--cat-health-bg)", "var(--cat-health-text)"],
  ["data", "V", "var(--cat-strength-bg)", "var(--cat-strength-text)"],
  ["security", "S", "var(--cat-live-bg)", "var(--cat-live-text)"],
] as const;
type Section = (typeof SECTIONS)[number][0];

const dateTr = (iso: string) =>
  new Date(iso).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });

/** Design: WebSettings / WebSettingsPrivacy (SettingsPanel). One URL per section. */
export function Settings() {
  const t = useT();
  const { section = "profile" } = useParams();
  const current = (SECTIONS.find(([k]) => k === section)?.[0] ?? "profile") as Section;
  return (
    <Page title={t.settings.title} heading={<Hero title={t.settings.title} lead={t.settings.lead} />}>
      <div className={s.layout}>
        <nav aria-label={t.settings.title} className={s.menu}>
          {SECTIONS.map(([k, icon, bg, fg]) => (
            <NavLink key={k} to={k === "profile" ? "/settings" : `/settings/${k}`} end className={s.menuItem}>
              <span className={s.icon} style={{ background: bg, color: fg }} aria-hidden="true">
                {icon}
              </span>
              {t.settings[k]}
            </NavLink>
          ))}
        </nav>
        <div className={s.section}>
          {current === "profile" && <ProfileSection />}
          {current === "notifications" && <NotificationsSection />}
          {current === "privacy" && <PrivacySection />}
          {current === "data" && <DataSection />}
          {current === "security" && <SecuritySection />}
        </div>
      </div>
    </Page>
  );
}

function ProfileSection() {
  const t = useT();
  const toast = useToast();
  const auth = useAuth();
  const me = auth.me!;
  const [form, setForm] = useState({
    display_name: me.user.display_name ?? "",
    phone: me.profile.phone ?? "",
    city: me.profile.city ?? "",
    locale: me.profile.locale as "tr" | "en",
    units: me.profile.units as "metric" | "imperial",
    theme: me.profile.theme as "system" | "light" | "dark",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      auth.setMe(
        await unwrap(
          api.PATCH("/api/v1/me/profile", {
            body: {
              ...(form.display_name.trim().length >= 2 ? { display_name: form.display_name.trim() } : {}),
              phone: form.phone.trim() || null,
              city: form.city.trim() || null,
              locale: form.locale,
              units: form.units,
              theme: form.theme,
            },
          }),
        ),
      );
      toast(t.settings.saved);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Card as="section" aria-labelledby="profile-h">
        <form onSubmit={save} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <h2 id="profile-h" style={{ fontSize: 20 }}>
            {t.settings.profile}
          </h2>
          {error && (
            <div role="alert" className={s.note}>
              {error}
            </div>
          )}
          <div className={s.fields}>
            <Field
              label={t.settings.name}
              value={form.display_name}
              maxLength={80}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            />
            <Field label={t.settings.email} value={me.user.email} readOnly hint={t.settings.emailLocked} />
            <Field
              label={t.settings.phone}
              type="tel"
              value={form.phone}
              maxLength={32}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
            <Field
              label={t.settings.city}
              value={form.city}
              maxLength={80}
              onChange={(e) => setForm({ ...form, city: e.target.value })}
            />
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 24 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>{t.settings.language}</span>
              <Segmented
                label={t.settings.language}
                value={form.locale}
                onChange={(v) => setForm({ ...form, locale: v })}
                options={[
                  ["tr", "Türkçe"],
                  ["en", "English"],
                ]}
              />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>{t.settings.units}</span>
              <Segmented
                label={t.settings.units}
                value={form.units}
                onChange={(v) => setForm({ ...form, units: v })}
                options={[
                  ["metric", t.settings.unitMetric],
                  ["imperial", t.settings.unitImperial],
                ]}
              />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontSize: 13, fontWeight: 500 }}>{t.settings.theme}</span>
              <Segmented
                label={t.settings.theme}
                value={form.theme}
                onChange={(v) => {
                  setForm({ ...form, theme: v });
                  applyTheme(v); // preview at once; saved with the form
                }}
                options={[
                  ["system", t.settings.themeSystem],
                  ["light", t.settings.themeLight],
                  ["dark", t.settings.themeDark],
                ]}
              />
            </div>
          </div>
          <Button type="submit" loading={busy} style={{ alignSelf: "flex-start" }}>
            {t.settings.save}
          </Button>
        </form>
      </Card>
      <Card as="section" aria-labelledby="mode-h">
        <h2 id="mode-h" style={{ fontSize: 20 }}>
          {t.settings.modeTitle}
        </h2>
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{t.settings.modeLead}</p>
        <ButtonLink to="/trainer" variant="secondary" style={{ alignSelf: "flex-start" }}>
          {t.settings.toTrainer}
        </ButtonLink>
      </Card>
      <Button variant="ghost" onClick={() => void auth.logout()} style={{ alignSelf: "flex-start" }}>
        {t.settings.logout}
      </Button>
    </>
  );
}

function NotificationsSection() {
  const t = useT();
  const auth = useAuth();
  const catalog = useCatalog();
  const [error, setError] = useState<string | null>(null);
  if (catalog.isPending) return <LoadingState />;
  if (catalog.isError) return <ErrorState onRetry={() => void catalog.refetch()} />;
  const c = catalog.data;
  const state = auth.me!.profile.notifications;
  const locked = new Set(c.locked_notifications);
  const channelLabel: Record<string, string> = {
    push: t.settings.channelPush,
    mail: t.settings.channelMail,
    sms: t.settings.channelSms,
  };

  async function flip(key: string, value: boolean) {
    setError(null);
    try {
      auth.setMe(
        await unwrap(api.PATCH("/api/v1/me/profile", { body: { notifications: { [key]: value } } })),
      );
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  return (
    <Card as="section" aria-labelledby="notif-h">
      <h2 id="notif-h" style={{ fontSize: 20 }}>
        {t.settings.notifications}
      </h2>
      {error && (
        <div role="alert" className={s.note}>
          {error}
        </div>
      )}
      <div style={{ overflowX: "auto" }}>
        <table className={s.matrix}>
          <thead>
            <tr>
              <th scope="col">
                <span className="visually-hidden">{t.settings.notifications}</span>
              </th>
              {c.notification_channels.map((ch) => (
                <th key={ch} scope="col">
                  {channelLabel[ch]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(c.notification_topics).map(([topic, o]) => (
              <tr key={topic}>
                <th scope="row" style={{ fontWeight: 500 }}>
                  <div className={s.rowText}>
                    <span>{o.tr}</span>
                    <span className={s.meta}>{o.hint}</span>
                  </div>
                </th>
                {c.notification_channels.map((ch) => {
                  const key = `${topic}|${ch}`;
                  const isLocked = locked.has(key);
                  return (
                    <td key={ch}>
                      <Switch
                        label={`${o.tr} · ${channelLabel[ch]}`}
                        checked={isLocked || !!state[key]}
                        disabled={isLocked}
                        onChange={(v) => void flip(key, v)}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={s.meta}>{t.settings.notifLead}</p>
    </Card>
  );
}

function PrivacySection() {
  const t = useT();
  const auth = useAuth();
  const texts = useConsentTexts();
  const qc = useQueryClient();
  const consents = useQuery({
    queryKey: ["consents"],
    queryFn: () => unwrap(api.GET("/api/v1/me/consents")),
  });
  const history = useQuery({
    queryKey: ["consent-history"],
    queryFn: () => unwrap(api.GET("/api/v1/me/consents/history")),
  });
  const [error, setError] = useState<string | null>(null);

  async function set(scope: ConsentScope, on: boolean) {
    setError(null);
    try {
      if (on) {
        const text = texts.data?.[scope];
        if (!text) return;
        await grantConsent(text);
      } else {
        if (!window.confirm(t.settings.withdrawConfirm)) return;
        await unwrap(api.DELETE("/api/v1/me/consents/{scope}", { params: { path: { scope } } }));
      }
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["consents"] }),
        qc.invalidateQueries({ queryKey: ["consent-history"] }),
        auth.reload(),
      ]);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  async function setMarketing(on: boolean) {
    try {
      auth.setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { marketing_opt_in: on } })));
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  const rows: Array<[ConsentScope, string, string]> = [
    ["health_data", t.settings.healthTitle, t.settings.healthDesc],
    ["cross_border_llm", t.settings.crossTitle, t.settings.crossDesc],
  ];
  return (
    <>
      <div className={s.note} role="note">
        <strong aria-hidden="true">i</strong>
        <span>{t.auth.medicalNote}</span>
      </div>
      <Card as="section" aria-labelledby="consent-h">
        <h2 id="consent-h" style={{ fontSize: 20 }}>
          {t.settings.consentsTitle}
        </h2>
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{t.settings.consentsLead}</p>
        {error && (
          <div role="alert" className={s.note}>
            {error}
          </div>
        )}
        {consents.isPending ? (
          <LoadingState />
        ) : (
          <div>
            {rows.map(([scope, title, desc]) => {
              const active = consents.data?.scopes[scope] as { granted_at?: string } | undefined;
              return (
                <div key={scope} className={s.row}>
                  <div className={s.rowText}>
                    <strong>{title}</strong>
                    <span style={{ fontSize: 14, color: "var(--color-text-body)" }}>{desc}</span>
                    <span className={s.meta}>
                      {active?.granted_at
                        ? fill(t.settings.givenOn, { date: dateTr(active.granted_at) })
                        : t.settings.notGiven}
                    </span>
                  </div>
                  <Switch label={title} checked={!!active} onChange={(v) => void set(scope, v)} />
                </div>
              );
            })}
            <div className={s.row}>
              <div className={s.rowText}>
                <strong>{t.settings.marketingTitle}</strong>
                <span style={{ fontSize: 14, color: "var(--color-text-body)" }}>
                  {t.settings.marketingDesc}
                </span>
              </div>
              <Switch
                label={t.settings.marketingTitle}
                checked={auth.me!.profile.marketing_opt_in}
                onChange={(v) => void setMarketing(v)}
              />
            </div>
          </div>
        )}
        <p className={s.meta}>{t.settings.bothNeeded}</p>
      </Card>
      {!!history.data?.length && (
        <Card as="section" aria-labelledby="history-h">
          <h2 id="history-h" style={{ fontSize: 18 }}>
            {t.settings.history}
          </h2>
          <ul
            style={{
              margin: 0,
              paddingLeft: 18,
              display: "flex",
              flexDirection: "column",
              gap: 6,
              fontSize: 14,
            }}
          >
            {history.data.slice(0, 10).map((h, i) => (
              <li key={`${h.scope}-${h.granted_at}-${i}`}>
                {dateTr(h.withdrawn_at ?? h.granted_at)} ·{" "}
                {h.scope === "health_data" ? t.settings.healthTitle : t.settings.crossTitle}:{" "}
                {h.withdrawn_at ? t.settings.withdrawn : t.settings.granted}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

function DataSection() {
  const t = useT();
  const auth = useAuth();
  const navigate = useNavigate();
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const confirmed = confirm.trim().toLocaleUpperCase("tr") === "SİL";

  async function exportData() {
    setError(null);
    try {
      const data = await unwrap(api.GET("/api/v1/me/export"));
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const a = Object.assign(document.createElement("a"), { href: url, download: "forma-verilerim.json" });
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  async function deleteHealth() {
    if (!window.confirm(t.settings.withdrawConfirm)) return;
    setError(null);
    try {
      await unwrap(api.DELETE("/api/v1/me/consents/{scope}", { params: { path: { scope: "health_data" } } }));
      await auth.reload();
      setMsg(t.settings.deleteHealthDone);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  async function eraseNow() {
    if (!confirmed || !password) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(api.POST("/api/v1/me/erase-now", { body: { password } }));
      await auth.logout();
      navigate("/login", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? t.auth.wrongLogin
          : errorText(err, t.states.errorBody),
      );
      setBusy(false);
    }
  }

  async function deleteAccount() {
    if (!confirmed) return;
    setBusy(true);
    setError(null);
    try {
      const { response } = await api.DELETE("/api/v1/me", {});
      if (!response.ok) throw new Error(String(response.status));
      await auth.logout();
      navigate("/login", { replace: true });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setBusy(false);
    }
  }

  return (
    <>
      <Card as="section" aria-labelledby="data-h">
        <h2 id="data-h" style={{ fontSize: 20 }}>
          {t.settings.data}
        </h2>
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{t.settings.dataLead}</p>
        {error && (
          <div role="alert" className={s.note}>
            {error}
          </div>
        )}
        {msg && (
          <div role="status" className={s.ok}>
            {msg}
          </div>
        )}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <Button variant="secondary" onClick={() => void exportData()}>
            {t.settings.export}
          </Button>
          <Button
            variant="secondary"
            onClick={() => void deleteHealth()}
            disabled={!auth.me!.health_processing_allowed && !auth.me!.profile.pain_areas.length}
          >
            {t.settings.deleteHealth}
          </Button>
        </div>
      </Card>
      <Card as="section" aria-labelledby="delete-h" style={{ borderColor: "var(--color-negative-bg)" }}>
        <h2 id="delete-h" style={{ fontSize: 20 }}>
          {t.settings.deleteTitle}
        </h2>
        <p style={{ margin: 0, color: "var(--color-text-body)" }}>{t.settings.deleteLead}</p>
        {!deleting ? (
          <Button variant="secondary" onClick={() => setDeleting(true)} style={{ alignSelf: "flex-start" }}>
            {t.settings.deleteAsk}
          </Button>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 360 }}>
            <Field
              label={t.settings.deleteType}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="off"
            />
            <Field
              label={t.settings.deleteNowPassword}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <Button
                onClick={() => void deleteAccount()}
                disabled={!confirmed}
                loading={busy}
                style={
                  confirmed
                    ? { background: "var(--color-inverse)", color: "var(--color-on-inverse)" }
                    : undefined
                }
              >
                {t.settings.deleteConfirm}
              </Button>
              <Button
                variant="secondary"
                onClick={() => void eraseNow()}
                disabled={!confirmed || !password}
                loading={busy}
              >
                {t.settings.deleteNow}
              </Button>
              <Button variant="ghost" onClick={() => (setDeleting(false), setConfirm(""), setPassword(""))}>
                {t.settings.cancel}
              </Button>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}

function SecuritySection() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => unwrap(api.GET("/api/v1/me/sessions")),
  });
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function change(e: FormEvent) {
    e.preventDefault();
    if (!current || next.length < 10) return;
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/me/password", { body: { current_password: current, new_password: next } }),
      );
      setDone(true);
      setCurrent("");
      setNext("");
      await qc.invalidateQueries({ queryKey: ["sessions"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  async function end(id: string) {
    try {
      await unwrap(api.DELETE("/api/v1/me/sessions/{session_id}", { params: { path: { session_id: id } } }));
      await qc.invalidateQueries({ queryKey: ["sessions"] });
    } catch (err) {
      toast(errorText(err, t.states.errorBody));
    }
  }

  return (
    <>
      <Card as="section" aria-labelledby="pw-h">
        <form onSubmit={change} style={{ display: "flex", flexDirection: "column", gap: 16, maxWidth: 420 }}>
          <h2 id="pw-h" style={{ fontSize: 20 }}>
            {t.settings.passwordTitle}
          </h2>
          {error && (
            <div role="alert" className={s.note}>
              {error}
            </div>
          )}
          {done && (
            <div role="status" className={s.ok}>
              {t.settings.passwordChanged}
            </div>
          )}
          <PasswordField
            label={t.settings.currentPassword}
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
          />
          <PasswordField
            meter
            label={t.auth.newPassword}
            autoComplete="new-password"
            maxLength={128}
            value={next}
            onChange={(e) => setNext(e.target.value)}
          />
          <Button
            type="submit"
            loading={busy}
            disabled={!current || next.length < 10}
            style={{ alignSelf: "flex-start" }}
          >
            {t.settings.changePassword}
          </Button>
        </form>
      </Card>
      <Card as="section" aria-labelledby="sess-h">
        <h2 id="sess-h" style={{ fontSize: 20 }}>
          {t.settings.sessionsTitle}
        </h2>
        {sessions.isPending && <LoadingState />}
        {sessions.isError && <ErrorState onRetry={() => void sessions.refetch()} />}
        <div>
          {sessions.data?.map((x) => (
            <div key={x.session_id} className={s.row}>
              <div className={s.rowText}>
                <strong style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {x.device ?? t.settings.unknownDevice}
                </strong>
                <span className={s.meta}>
                  {x.current
                    ? t.settings.thisDevice
                    : fill(t.settings.lastActive, { date: dateTr(x.last_active_at) })}
                </span>
              </div>
              {!x.current && (
                <Button variant="secondary" size="small" onClick={() => void end(x.session_id)}>
                  {t.settings.endSession}
                </Button>
              )}
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
