import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip, Tag } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { DeniedState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Catalog = {
  roles: { id: string; name: string; desc: string }[];
  groups: { name: string; perms: { id: string; name: string }[] }[];
  grants: Record<string, string[]>;
  plans: { id: string; name: string; audience: string }[];
  features: { id: string; audience: string; label: string; enforced: boolean }[];
};

/** Effective permissions: the admin's own, or (super only) a previewed role's. */
const Perms = createContext<{ can: (p: string) => boolean; catalog: Catalog | undefined }>({
  can: () => false,
  catalog: undefined,
});
export const useCan = () => useContext(Perms);

function useCatalog() {
  return useQuery({
    queryKey: ["admin-catalog"],
    queryFn: async () => (await unwrap(api.GET("/api/v1/admin/catalog"))) as unknown as Catalog,
  });
}

/** Design: WebAdmin. Its own dark shell; tabs are routes; every action checks a permission server-side too. */
export function AdminShell() {
  const t = useT();
  const { me } = useAuth();
  const catalog = useCatalog();
  const [viewAs, setViewAs] = useState<string | null>(null);
  useEffect(() => {
    document.title = `${t.admin.navLink} · Forma`;
  }, [t]);
  if (!me?.admin)
    return (
      <main id="main" style={{ padding: 40 }}>
        <DeniedState />
      </main>
    );
  const own = new Set(me.admin.perms);
  const isSuper = me.admin.role === "super";
  const previewed = viewAs && viewAs !== "super" ? new Set(catalog.data?.grants[viewAs] ?? []) : null;
  const can = (p: string) => (previewed ? previewed.has(p) : own.has(p));
  const roleName = (id: string) => catalog.data?.roles.find((r) => r.id === id)?.name ?? id;
  const tabs: [string, string, string | null][] = [
    ["", t.admin.tabOverview, "overview"],
    ["features", t.admin.tabFeatures, null],
    ["accounts", t.admin.tabAccounts, "users_view"],
    ["roles", t.admin.tabRoles, null],
    ["trainer-applications", t.admin.tabApplications, "trainer_approve"],
  ];
  return (
    <Perms.Provider value={{ can, catalog: catalog.data }}>
      <div style={{ display: "grid", gridTemplateColumns: "260px minmax(0, 1fr)", minHeight: "100vh" }}>
        <aside
          style={{
            background: "var(--color-brand-dark)",
            color: "#fff",
            padding: "24px 16px",
            display: "flex",
            flexDirection: "column",
            gap: 20,
          }}
        >
          <Link to="/admin" style={{ color: "#fff", textDecoration: "none", fontWeight: 600, fontSize: 20 }}>
            forma{" "}
            <span style={{ fontSize: 12, color: "var(--color-lime)", letterSpacing: "0.08em" }}>
              {t.admin.brand}
            </span>
          </Link>
          <nav aria-label={t.admin.navLink} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {tabs.map(([path, label, perm]) => (
              <NavLink
                key={path}
                to={path ? `/admin/${path}` : "/admin"}
                end
                style={({ isActive }) => ({
                  color: isActive ? "#fff" : "rgba(255,255,255,0.75)",
                  background: isActive ? "rgba(255,255,255,0.14)" : "transparent",
                  fontWeight: isActive ? 600 : 500,
                  padding: "10px 12px",
                  borderRadius: 10,
                  textDecoration: "none",
                  opacity: perm && !can(perm) ? 0.5 : 1,
                })}
              >
                {label}
              </NavLink>
            ))}
          </nav>
          {isSuper && (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <label htmlFor="view-as" style={{ fontSize: 13, fontWeight: 600 }}>
                {t.admin.viewAs}
              </label>
              <span style={{ fontSize: 12, color: "rgba(255,255,255,0.7)" }}>{t.admin.viewAsHint}</span>
              <select
                id="view-as"
                value={viewAs ?? "super"}
                onChange={(e) => setViewAs(e.target.value === "super" ? null : e.target.value)}
                style={{ height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" }}
              >
                {catalog.data?.roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <span style={{ marginTop: "auto", fontSize: 12, color: "rgba(255,255,255,0.7)" }}>
            {me.user.email}
          </span>
          <Link to="/" style={{ color: "rgba(255,255,255,0.85)", fontSize: 14 }}>
            {t.admin.backToApp}
          </Link>
        </aside>
        <main
          id="main"
          style={{
            padding: "32px 40px 72px",
            display: "flex",
            flexDirection: "column",
            gap: 24,
            minWidth: 0,
          }}
        >
          {previewed && (
            <div
              role="status"
              style={{
                display: "flex",
                gap: 12,
                alignItems: "center",
                padding: "12px 16px",
                borderRadius: 14,
                background: "var(--color-warning-bg)",
                color: "var(--color-warning-text)",
              }}
            >
              <span style={{ flex: 1 }}>{fill(t.admin.viewingAs, { role: roleName(viewAs!) })}</span>
              <Button size="small" variant="secondary" onClick={() => setViewAs(null)}>
                {t.admin.backToSuper}
              </Button>
            </div>
          )}
          <Outlet />
        </main>
      </div>
    </Perms.Provider>
  );
}

function Heading({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <header style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontSize: 13, fontWeight: 600, color: "var(--color-brand-text)" }}>{eyebrow}</span>
      <h1 style={{ fontSize: 40, letterSpacing: "-0.03em" }}>{title}</h1>
    </header>
  );
}

/** Audit action codes → what a person reads. */
const ACTIONS: Record<string, string> = {
  "features.update": "plan özelliklerini değiştirdi",
  "user.override": "kullanıcıya özel erişim tanımladı",
  "user.plan": "kullanıcının planını değiştirdi",
  "user.suspend": "hesabı askıya aldı",
  "user.activate": "hesabı yeniden açtı",
  "users.export": "üye listesini indirdi",
  "role.perms": "rol yetkilerini değiştirdi",
  "admin.grant": "yönetici ekledi",
  "admin.role": "yöneticinin rolünü değiştirdi",
  "admin.remove": "yöneticiliği kaldırdı",
  "trainer.approve": "hoca başvurusunu onayladı",
  "trainer.reject": "hoca başvurusunu reddetti",
};

function NoPerm() {
  const t = useT();
  return (
    <Card as="section" role="note">
      <span>{t.admin.noPerm}</span>
    </Card>
  );
}

// --- Overview ---------------------------------------------------------------------------------

export function AdminOverview() {
  const t = useT();
  const { can } = useCan();
  const q = useQuery({
    queryKey: ["admin-overview"],
    enabled: can("overview"),
    queryFn: () => unwrap(api.GET("/api/v1/admin/overview")),
  });
  const audit = useQuery({
    queryKey: ["admin-audit"],
    enabled: can("log_view"),
    queryFn: () => unwrap(api.GET("/api/v1/admin/audit")),
  });
  const head = <Heading eyebrow={t.admin.eyebrowOverview} title={t.admin.tabOverview} />;
  if (!can("overview"))
    return (
      <>
        {head}
        <NoPerm />
      </>
    );
  if (q.isPending)
    return (
      <>
        {head}
        <LoadingState />
      </>
    );
  if (q.isError)
    return (
      <>
        {head}
        <ErrorState onRetry={() => void q.refetch()} />
      </>
    );
  const o = q.data;
  const pct = (n: number) => (o.members ? Math.round((100 * n) / o.members) : 0);
  const kpis: [string, string, string, string][] = [
    [
      t.admin.kpiMembers,
      o.members.toLocaleString("tr-TR"),
      fill(t.admin.kpiMembersSub, { n: o.new_members }),
      "yoga",
    ],
    [
      t.admin.kpiTrainers,
      String(o.trainers),
      fill(t.admin.kpiTrainersSub, { n: o.pending_applications }),
      "cardio",
    ],
    [
      t.admin.kpiLessons,
      String(o.lessons_week),
      o.class_fill_pct === null
        ? t.admin.kpiLessonsSubNone
        : fill(t.admin.kpiLessonsSub, { n: o.class_fill_pct }),
      "live",
    ],
    [t.admin.kpiPremium, `%${pct(o.premium)}`, fill(t.admin.kpiPremiumSub, { n: o.premium }), "strength"],
  ];
  return (
    <>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: 1 }}>{head}</div>
        {can("export") && (
          <a
            href={`${import.meta.env.VITE_API_URL ?? ""}/api/v1/admin/accounts.csv`}
            onClick={(e) => {
              e.preventDefault();
              void downloadCsv();
            }}
            style={{ fontWeight: 600, color: "var(--color-brand-text)" }}
          >
            {t.admin.export}
          </a>
        )}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 16 }}>
        {kpis.map(([label, value, sub, cat]) => (
          <section
            key={label}
            aria-label={label}
            style={{
              background: `var(--cat-${cat}-bg)`,
              color: `var(--cat-${cat}-text)`,
              borderRadius: 20,
              padding: 20,
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <span style={{ fontSize: 13, fontWeight: 600 }}>{label}</span>
            <strong style={{ fontSize: 32, fontWeight: 600, letterSpacing: "-0.02em" }}>{value}</strong>
            <span style={{ fontSize: 13 }}>{sub}</span>
          </section>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16 }}>
        <Card as="section" aria-labelledby="use-h">
          <h2 id="use-h" style={{ fontSize: 20 }}>
            {t.admin.usage}
          </h2>
          <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.admin.usageLead}</span>
          <ul
            style={{
              margin: 0,
              padding: 0,
              listStyle: "none",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            {Object.entries(o.usage).map(([k, n]) => (
              <li key={k} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <span style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                  <span>{t.admin[`usage_${k as "ai_coach"}`]}</span>
                  <strong style={{ fontWeight: 600 }}>%{pct(n)}</strong>
                </span>
                <span
                  aria-hidden="true"
                  style={{
                    height: 8,
                    borderRadius: 999,
                    background: "var(--color-line)",
                    overflow: "hidden",
                  }}
                >
                  <span
                    style={{
                      display: "block",
                      height: "100%",
                      width: `${pct(n)}%`,
                      background: "var(--color-brand)",
                      borderRadius: 4,
                    }}
                  />
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card as="section" aria-labelledby="rec-h">
          <h2 id="rec-h" style={{ fontSize: 20 }}>
            {t.admin.recent}
          </h2>
          {!can("log_view") ? (
            <span style={{ color: "var(--color-text-secondary)" }}>{t.admin.noPerm}</span>
          ) : !audit.data?.length ? (
            <span style={{ color: "var(--color-text-secondary)" }}>{t.admin.recentEmpty}</span>
          ) : (
            <ul
              style={{
                margin: 0,
                padding: 0,
                listStyle: "none",
                display: "flex",
                flexDirection: "column",
                gap: 8,
                fontSize: 14,
              }}
            >
              {audit.data.slice(0, 12).map((a, i) => (
                <li
                  key={i}
                  style={{ display: "flex", gap: 8, borderTop: "1px solid var(--color-line)", paddingTop: 8 }}
                >
                  <span style={{ flex: 1 }}>
                    <strong style={{ fontWeight: 600 }}>{a.admin ?? "—"}</strong>{" "}
                    {ACTIONS[a.action] ?? a.action}
                    {a.target ? ` · ${a.target.slice(0, 8)}` : ""}
                  </span>
                  <span style={{ color: "var(--color-text-secondary)", whiteSpace: "nowrap" }}>
                    {new Date(a.created_at).toLocaleString("tr-TR", {
                      day: "numeric",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

async function downloadCsv() {
  const { data } = await api.GET("/api/v1/admin/accounts.csv", { parseAs: "blob" });
  if (!(data instanceof Blob)) return;
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = "forma-users.csv";
  a.click();
  URL.revokeObjectURL(url);
}

// --- Features ---------------------------------------------------------------------------------

export function AdminFeatures() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const { can, catalog } = useCan();
  const q = useQuery({
    queryKey: ["admin-features"],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/features")) as Promise<Record<string, Record<string, boolean>>>,
  });
  const [draft, setDraft] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const head = <Heading eyebrow={t.admin.eyebrowFeatures} title={t.admin.tabFeatures} />;
  if (q.isPending || !catalog)
    return (
      <>
        {head}
        <LoadingState />
      </>
    );
  if (q.isError)
    return (
      <>
        {head}
        <ErrorState onRetry={() => void q.refetch()} />
      </>
    );
  const editable = can("features_edit");
  const value = (plan: string, f: string) => draft[`${plan}|${f}`] ?? q.data[plan]?.[f] ?? false;
  const changes = Object.entries(draft).filter(([k, v]) => {
    const [p, f] = k.split("|");
    return (q.data[p!]?.[f!] ?? false) !== v;
  });

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.PUT("/api/v1/admin/features", {
          body: {
            changes: changes.map(([k, enabled]) => {
              const [plan, feature] = k.split("|");
              return { plan: plan!, feature: feature!, enabled };
            }),
          },
        }),
      );
      setDraft({});
      toast(t.admin.saved);
      await qc.invalidateQueries({ queryKey: ["admin-features"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {head}
      <p style={{ margin: 0, maxWidth: 760, color: "var(--color-text-secondary)" }}>
        {editable ? t.admin.featuresLead : t.admin.readOnly}
      </p>
      {(["member", "trainer"] as const).map((aud) => {
        const plans = catalog.plans.filter((p) => p.audience === aud);
        const feats = catalog.features.filter((f) => f.audience === aud);
        return (
          <Card as="section" key={aud} aria-label={aud === "member" ? t.admin.members : t.admin.trainers}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
              <thead>
                <tr>
                  <th scope="col" style={{ textAlign: "left", fontWeight: 600, padding: "8px 4px" }}>
                    {aud === "member" ? t.admin.members : t.admin.trainers}
                  </th>
                  {plans.map((p) => (
                    <th key={p.id} scope="col" style={{ fontWeight: 600 }}>
                      {p.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {feats.map((f) => (
                  <tr key={f.id} style={{ borderTop: "1px solid var(--color-line)" }}>
                    <th scope="row" style={{ textAlign: "left", fontWeight: 500, padding: "10px 4px" }}>
                      {f.label}
                      {!f.enforced && (
                        <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
                          {" "}
                          · {t.admin.notEnforced}
                        </span>
                      )}
                    </th>
                    {plans.map((p) => (
                      <td key={p.id} style={{ textAlign: "center" }}>
                        <input
                          type="checkbox"
                          aria-label={`${f.label} · ${p.name}`}
                          checked={value(p.id, f.id)}
                          disabled={!editable}
                          onChange={(e) => setDraft({ ...draft, [`${p.id}|${f.id}`]: e.target.checked })}
                          style={{ width: 20, height: 20 }}
                        />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        );
      })}
      {error && <div role="alert">{error}</div>}
      {editable && (
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <Button disabled={changes.length === 0} loading={busy} onClick={() => void save()}>
            {t.admin.save}
          </Button>
          <Button variant="ghost" disabled={changes.length === 0} onClick={() => setDraft({})}>
            {t.admin.cancel}
          </Button>
          {changes.length > 0 && (
            <span style={{ fontSize: 13, color: "var(--color-warning-text)" }}>
              {fill(t.admin.unsaved, { n: changes.length })}
            </span>
          )}
        </div>
      )}
    </>
  );
}

// --- Accounts ---------------------------------------------------------------------------------

export function AdminAccounts() {
  const t = useT();
  const { can } = useCan();
  const [kind, setKind] = useState<"member" | "trainer">("member");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["admin-accounts", kind, q],
    enabled: can("users_view"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/accounts", {
          params: { query: { kind, ...(q.trim() ? { q: q.trim() } : {}) } },
        }),
      ),
  });
  const head = <Heading eyebrow={t.admin.eyebrowAccounts} title={t.admin.tabAccounts} />;
  if (!can("users_view"))
    return (
      <>
        {head}
        <NoPerm />
      </>
    );
  return (
    <>
      {head}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(280px, 1fr) minmax(320px, 1.2fr)",
          gap: 16,
          alignItems: "start",
        }}
      >
        <Card as="section" aria-label={t.admin.tabAccounts}>
          <div role="group" style={{ display: "flex", gap: 8 }}>
            <Chip
              selected={kind === "member"}
              onClick={() => {
                setKind("member");
                setSel(null);
              }}
            >
              {t.admin.members}
            </Chip>
            <Chip
              selected={kind === "trainer"}
              onClick={() => {
                setKind("trainer");
                setSel(null);
              }}
            >
              {t.admin.trainers}
            </Chip>
          </div>
          <Field label={t.admin.search} value={q} maxLength={80} onChange={(e) => setQ(e.target.value)} />
          {list.isPending ? (
            <LoadingState />
          ) : list.isError ? (
            <ErrorState onRetry={() => void list.refetch()} />
          ) : list.data.length === 0 ? (
            <span style={{ color: "var(--color-text-secondary)" }}>{t.admin.noResults}</span>
          ) : (
            <ul style={{ margin: 0, padding: 0, listStyle: "none" }}>
              {list.data.map((u) => (
                <li key={u.user_id} style={{ borderTop: "1px solid var(--color-line)" }}>
                  <button
                    type="button"
                    aria-pressed={sel === u.user_id}
                    onClick={() => setSel(u.user_id)}
                    style={{
                      all: "unset",
                      boxSizing: "border-box",
                      width: "100%",
                      cursor: "pointer",
                      padding: "10px 4px",
                      display: "flex",
                      gap: 8,
                      alignItems: "center",
                    }}
                  >
                    <span style={{ flex: 1, display: "flex", flexDirection: "column" }}>
                      <strong style={{ fontWeight: 600 }}>{u.name}</strong>
                      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{u.email}</span>
                    </span>
                    <Tag>{u.plan}</Tag>
                    {!u.is_active && <Tag tone="negative">{t.admin.suspended}</Tag>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {sel ? (
          <AccountDetail id={sel} />
        ) : (
          <Card as="section">
            <span style={{ color: "var(--color-text-secondary)" }}>{t.admin.selectUser}</span>
          </Card>
        )}
      </div>
    </>
  );
}

function AccountDetail({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const { can, catalog } = useCan();
  const q = useQuery({
    queryKey: ["admin-account", id],
    queryFn: () => unwrap(api.GET("/api/v1/admin/accounts/{user_id}", { params: { path: { user_id: id } } })),
  });
  const [reason, setReason] = useState("");
  const [plan, setPlan] = useState<"free" | "premium">("premium");
  const [days, setDays] = useState(30);
  const [error, setError] = useState<string | null>(null);
  if (!q.data) return <LoadingState />;
  const u = q.data;
  async function run(fn: () => Promise<unknown>) {
    setError(null);
    try {
      qc.setQueryData(["admin-account", id], await fn());
      await qc.invalidateQueries({ queryKey: ["admin-accounts"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  const memberFeatures = (catalog?.features ?? []).filter((f) => f.audience === "member");
  return (
    <Card as="section" aria-labelledby="ad-h">
      <h2 id="ad-h" style={{ fontSize: 20 }}>
        {u.name}
      </h2>
      <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
        {u.email} · {u.is_active ? t.admin.active : t.admin.suspended}
      </span>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
        <Field
          label={t.admin.suspendReason}
          value={reason}
          maxLength={200}
          disabled={!can("suspend")}
          onChange={(e) => setReason(e.target.value)}
        />
        <Button
          size="small"
          variant="secondary"
          disabled={!can("suspend")}
          onClick={() =>
            void run(() =>
              unwrap(
                api.POST("/api/v1/admin/accounts/{user_id}/active", {
                  params: { path: { user_id: id } },
                  body: { active: !u.is_active, reason: reason.trim() || null },
                }),
              ),
            )
          }
        >
          {u.is_active ? t.admin.suspend : t.admin.activate}
        </Button>
      </div>
      <fieldset
        style={{
          border: 0,
          padding: 0,
          margin: 0,
          display: "flex",
          gap: 8,
          alignItems: "flex-end",
          flexWrap: "wrap",
        }}
        disabled={!can("plan_change")}
      >
        <legend style={{ fontWeight: 600, marginBottom: 6 }}>
          {t.admin.plan}: {u.member_plan}
        </legend>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <span style={{ fontSize: 13 }}>{t.admin.plan}</span>
          <select
            value={plan}
            onChange={(e) => setPlan(e.target.value as "free" | "premium")}
            style={{ height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" }}
          >
            <option value="free">Ücretsiz</option>
            <option value="premium">Premium</option>
          </select>
        </label>
        {plan === "premium" && (
          <Field
            label={t.admin.planDays}
            type="number"
            min={1}
            max={730}
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          />
        )}
        <Button
          size="small"
          onClick={() =>
            void run(() =>
              unwrap(
                api.POST("/api/v1/admin/accounts/{user_id}/plan", {
                  params: { path: { user_id: id } },
                  body: { audience: "member", plan, days },
                }),
              ),
            )
          }
        >
          {t.admin.applyPlan}
        </Button>
      </fieldset>
      <h3 style={{ fontSize: 17 }}>{t.admin.featureAccess}</h3>
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.admin.featureAccessHint}</span>
      <ul
        style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 8 }}
      >
        {memberFeatures.map((f) => {
          const ov = u.overrides[f.id];
          const on = u.features.includes(f.id);
          const set = (enabled: boolean | null) =>
            void run(() =>
              unwrap(
                api.PUT("/api/v1/admin/accounts/{user_id}/overrides", {
                  params: { path: { user_id: id } },
                  body: { feature: f.id, enabled },
                }),
              ),
            );
          return (
            <li key={f.id} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <span style={{ flex: 1 }}>
                {f.label} ·{" "}
                <span style={{ color: "var(--color-text-secondary)", fontSize: 13 }}>
                  {ov === undefined ? t.admin.fromPlan : ov ? t.admin.granted : t.admin.revoked}
                </span>
              </span>
              <Tag tone={on ? "brand" : undefined}>{on ? t.admin.active : "—"}</Tag>
              <Button
                size="small"
                variant="secondary"
                disabled={!can("override") || on}
                onClick={() => set(true)}
              >
                {t.admin.grant}
              </Button>
              <Button
                size="small"
                variant="secondary"
                disabled={!can("override") || !on}
                onClick={() => set(false)}
              >
                {t.admin.revoke}
              </Button>
              {ov !== undefined && (
                <Button size="small" variant="ghost" disabled={!can("override")} onClick={() => set(null)}>
                  {t.admin.reset}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {error && <div role="alert">{error}</div>}
    </Card>
  );
}

// --- Roles ------------------------------------------------------------------------------------

export function AdminRoles() {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const { can, catalog } = useCan();
  const admins = useQuery({
    queryKey: ["admin-admins"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/admins")),
  });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("support");
  const [error, setError] = useState<string | null>(null);
  const head = <Heading eyebrow={t.admin.eyebrowRoles} title={t.admin.tabRoles} />;
  if (!catalog)
    return (
      <>
        {head}
        <LoadingState />
      </>
    );
  const editable = can("admin_manage");
  const has = (r: string, p: string) => r === "super" || (catalog.grants[r] ?? []).includes(p);

  async function run(fn: () => Promise<unknown>, note?: string) {
    setError(null);
    try {
      await fn();
      if (note) toast(note);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["admin-catalog"] }),
        qc.invalidateQueries({ queryKey: ["admin-admins"] }),
      ]);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  function toggle(r: string, p: string) {
    const next = new Set(catalog!.grants[r] ?? []);
    if (next.has(p)) next.delete(p);
    else next.add(p);
    void run(
      () =>
        unwrap(
          api.PUT("/api/v1/admin/roles/{role}/perms", {
            params: { path: { role: r } },
            body: { perms: [...next] },
          }),
        ),
      t.admin.saved,
    );
  }

  return (
    <>
      {head}
      <p style={{ margin: 0, maxWidth: 760, color: "var(--color-text-secondary)" }}>
        {editable ? t.admin.rolesLead : t.admin.readOnly}
      </p>
      <Card as="section" aria-label={t.admin.tabRoles} style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", fontSize: 14, minWidth: 720 }}>
          <thead>
            <tr>
              <th />
              {catalog.roles.map((r) => (
                <th key={r.id} scope="col" style={{ fontWeight: 600, padding: "6px 8px" }}>
                  {r.name}
                  {r.id === "super" ? ` · ${t.admin.locked}` : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {catalog.groups.flatMap((g) => [
              <tr key={g.name}>
                <th
                  colSpan={catalog.roles.length + 1}
                  scope="colgroup"
                  style={{
                    textAlign: "left",
                    paddingTop: 12,
                    color: "var(--color-text-secondary)",
                    fontWeight: 600,
                  }}
                >
                  {g.name}
                </th>
              </tr>,
              ...g.perms.map((p) => (
                <tr key={p.id} style={{ borderTop: "1px solid var(--color-line)" }}>
                  <th scope="row" style={{ textAlign: "left", fontWeight: 500, padding: "8px 4px" }}>
                    {p.name}
                  </th>
                  {catalog.roles.map((r) => (
                    <td key={r.id} style={{ textAlign: "center" }}>
                      <input
                        type="checkbox"
                        aria-label={`${p.name} · ${r.name}`}
                        checked={has(r.id, p.id)}
                        disabled={!editable || r.id === "super"}
                        onChange={() => toggle(r.id, p.id)}
                        style={{ width: 18, height: 18 }}
                      />
                    </td>
                  ))}
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </Card>
      <Card as="section" aria-labelledby="adm-h">
        <h2 id="adm-h" style={{ fontSize: 20 }}>
          {fill(t.admin.adminsCount, { n: admins.data?.length ?? 0 })}
        </h2>
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          {(admins.data ?? []).map((a) => (
            <li
              key={a.user_id}
              style={{
                display: "flex",
                gap: 8,
                alignItems: "center",
                flexWrap: "wrap",
                borderTop: "1px solid var(--color-line)",
                paddingTop: 8,
              }}
            >
              <span style={{ flex: 1, display: "flex", flexDirection: "column" }}>
                <strong style={{ fontWeight: 600 }}>{a.name}</strong>
                <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                  {a.email} ·{" "}
                  {fill(t.admin.lastLogin, {
                    date: a.last_login_at
                      ? new Date(a.last_login_at).toLocaleDateString("tr-TR")
                      : t.admin.never,
                  })}
                </span>
              </span>
              <select
                aria-label={`${t.admin.role} · ${a.name}`}
                value={a.role}
                disabled={!editable}
                onChange={(e) =>
                  void run(
                    () =>
                      unwrap(
                        api.PATCH("/api/v1/admin/admins/{user_id}", {
                          params: { path: { user_id: a.user_id } },
                          body: { role: e.target.value as "support" },
                        }),
                      ),
                    t.admin.saved,
                  )
                }
                style={{ height: 36, borderRadius: 10, padding: "0 8px", font: "inherit" }}
              >
                {catalog.roles.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
              <Button
                size="small"
                variant="ghost"
                disabled={!editable}
                onClick={() =>
                  void run(() =>
                    unwrap(
                      api.PATCH("/api/v1/admin/admins/{user_id}", {
                        params: { path: { user_id: a.user_id } },
                        body: { role: null },
                      }),
                    ),
                  )
                }
              >
                {t.admin.removeAdmin}
              </Button>
            </li>
          ))}
        </ul>
        <h3 style={{ fontSize: 17 }}>{t.admin.invite}</h3>
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.admin.inviteHint}</span>
        <div style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
          <Field
            label={t.admin.email}
            type="email"
            value={email}
            maxLength={255}
            disabled={!editable}
            onChange={(e) => setEmail(e.target.value)}
          />
          <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span style={{ fontSize: 13 }}>{t.admin.role}</span>
            <select
              value={role}
              disabled={!editable}
              onChange={(e) => setRole(e.target.value)}
              style={{ height: 44, borderRadius: 12, padding: "0 10px", font: "inherit" }}
            >
              {catalog.roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          <Button
            disabled={!editable || !email.includes("@")}
            onClick={() =>
              void run(async () => {
                await unwrap(
                  api.POST("/api/v1/admin/admins", {
                    body: { email: email.trim(), role: role as "support" },
                  }),
                );
                setEmail("");
              }, t.admin.invited)
            }
          >
            {t.admin.inviteSend}
          </Button>
        </div>
        {error && <div role="alert">{error}</div>}
      </Card>
    </>
  );
}
