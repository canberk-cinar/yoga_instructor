import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Tag } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { lira } from "../../lib/payments";
import { errorText } from "../auth/AuthLayout";

type Kind = "personal" | "private_company" | "limited_company";

/** Valid Turkish IBAN (TR + 24 digits, mod 97), the same check as the server. */
export function validIban(raw: string): boolean {
  const s = raw.replace(/\s/g, "").toUpperCase();
  if (!/^TR\d{24}$/.test(s)) return false;
  const moved = s.slice(4) + s.slice(0, 4);
  let rem = 0;
  for (const ch of moved) {
    const v = /\d/.test(ch) ? ch : String(ch.charCodeAt(0) - 55);
    for (const d of v) rem = (rem * 10 + Number(d)) % 97;
  }
  return rem === 1;
}

/** Design: WebTrainerEarnings. Earnings by state, the payout account, commission. */
export function Income() {
  const t = useT();
  const q = useQuery({ queryKey: ["earnings"], queryFn: () => unwrap(api.GET("/api/v1/trainer/earnings")) });
  const [editing, setEditing] = useState(false);
  if (q.isPending)
    return (
      <Page title={t.income.title}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.income.title}>
        <ErrorState onRetry={() => void q.refetch()} />
      </Page>
    );
  const e = q.data;
  const stat = (label: string, value: number) => (
    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
      <span style={{ fontSize: 13, color: "rgba(255,255,255,0.74)" }}>{label}</span>
      <strong style={{ fontSize: 32, fontWeight: 600, letterSpacing: "-0.02em" }}>₺{lira(value)}</strong>
    </div>
  );
  return (
    <Page title={t.income.title} heading={null}>
      <section
        aria-labelledby="inc-h"
        style={{
          background: "var(--color-brand-dark)",
          color: "#fff",
          borderRadius: 28,
          padding: "32px 40px",
          display: "flex",
          flexDirection: "column",
          gap: 18,
        }}
      >
        <h1 id="inc-h" style={{ fontSize: 40, letterSpacing: "-0.03em" }}>
          {t.income.title}
        </h1>
        <div style={{ display: "flex", gap: 40, flexWrap: "wrap" }}>
          {stat(t.income.month, e.month_net)}
          {stat(t.income.pending, e.pending)}
          {stat(t.income.released, e.released)}
        </div>
        <span style={{ fontSize: 14, color: "rgba(255,255,255,0.74)" }}>
          {fill(t.income.commission, { n: e.commission_pct })} · {t.income.pendingNote}
        </span>
      </section>
      {e.commission_pct > 8 && <ProTrial />}

      {!e.account || editing ? (
        <AccountForm onDone={() => setEditing(false)} />
      ) : (
        <Card as="section" aria-labelledby="acc-h">
          <h2 id="acc-h" style={{ fontSize: 20 }}>
            {t.income.account}
          </h2>
          <span>
            {e.account.legal_name} · {t.income[`kind_${e.account.kind as Kind}`]}
          </span>
          <span style={{ fontFamily: "ui-monospace, monospace" }}>{e.account.iban_masked}</span>
          <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.income.secureNote}</span>
          <div>
            <Button variant="secondary" size="small" onClick={() => setEditing(true)}>
              {t.income.change}
            </Button>
          </div>
        </Card>
      )}

      <Card as="section" aria-labelledby="led-h">
        <h2 id="led-h" style={{ fontSize: 20 }}>
          {t.income.ledger}
        </h2>
        {e.items.length === 0 ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.income.ledgerEmpty}</span>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ textAlign: "left", color: "var(--color-text-secondary)" }}>
                <th scope="col" style={{ fontWeight: 500, padding: "6px 4px" }}>
                  {t.income.date}
                </th>
                <th scope="col" style={{ fontWeight: 500 }}>
                  {t.income.item}
                </th>
                <th scope="col" style={{ fontWeight: 500, textAlign: "right" }}>
                  {t.income.gross}
                </th>
                <th scope="col" style={{ fontWeight: 500, textAlign: "right" }}>
                  {t.income.net}
                </th>
                <th scope="col" style={{ fontWeight: 500 }} />
              </tr>
            </thead>
            <tbody>
              {e.items.map((it) => (
                <tr key={it.earning_id} style={{ borderTop: "1px solid var(--color-line)" }}>
                  <td style={{ padding: "8px 4px" }}>{new Date(it.lesson_at).toLocaleDateString("tr-TR")}</td>
                  <td>{t.income[`lesson_${it.purpose as "booking"}`]}</td>
                  <td style={{ textAlign: "right" }}>₺{lira(it.gross)}</td>
                  <td style={{ textAlign: "right", fontWeight: 600 }}>₺{lira(it.net - it.reversed)}</td>
                  <td style={{ paddingLeft: 12 }}>
                    <Tag
                      tone={
                        it.status === "released" ? "brand" : it.status === "pending" ? "warning" : "negative"
                      }
                    >
                      {t.income[`status_${it.status as "pending"}`]}
                    </Tag>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </Page>
  );
}

function ProTrial() {
  const t = useT();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function start() {
    setBusy(true);
    try {
      await unwrap(api.POST("/api/v1/subscription/trial", { body: { plan: "pro", period: "month" } }));
      await qc.invalidateQueries({ queryKey: ["earnings"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card
      as="section"
      aria-label={t.income.tryPro}
      style={{ flexDirection: "row", alignItems: "center", gap: 12, flexWrap: "wrap" }}
    >
      <span style={{ flex: 1 }}>{t.income.proHint}</span>
      {error && <span role="alert">{error}</span>}
      <Button variant="secondary" loading={busy} onClick={() => void start()}>
        {t.income.tryPro}
      </Button>
    </Card>
  );
}

function AccountForm({ onDone }: { onDone: () => void }) {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({
    kind: "personal" as Kind,
    legal_name: "",
    iban: "",
    identity: "",
    tax_office: "",
    tax_number: "",
    address: "",
    city: "",
    agree: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });
  const ibanBad = f.iban.replace(/\s/g, "").length >= 26 && !validIban(f.iban);
  const ok =
    f.agree &&
    f.legal_name.trim().length >= 3 &&
    validIban(f.iban) &&
    f.address.trim().length >= 5 &&
    f.city.trim().length >= 2 &&
    (f.kind === "limited_company" || f.identity.length === 11) &&
    (f.kind === "personal" || f.tax_office.trim()) &&
    (f.kind !== "limited_company" || /^\d{10}$/.test(f.tax_number));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.PUT("/api/v1/trainer/payout-account", {
          body: {
            kind: f.kind,
            legal_name: f.legal_name.trim(),
            iban: f.iban.replace(/\s/g, "").toUpperCase(),
            identity_number: f.kind === "limited_company" ? null : f.identity,
            tax_office: f.kind === "personal" ? null : f.tax_office.trim(),
            tax_number: f.kind === "limited_company" ? f.tax_number : null,
            address: f.address.trim(),
            city: f.city.trim(),
            accept_terms: true,
          },
        }),
      );
      toast(t.income.saved);
      await qc.invalidateQueries({ queryKey: ["earnings"] });
      onDone();
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="section" aria-labelledby="af-h">
      <h2 id="af-h" style={{ fontSize: 20 }}>
        {t.income.account}
      </h2>
      <span role="note" style={{ color: "var(--color-warning-text)" }}>
        {t.income.accountMissing}
      </span>
      <Segmented
        label={t.income.kind}
        value={f.kind}
        onChange={(v) => set({ kind: v })}
        options={[
          ["personal", t.income.kind_personal],
          ["private_company", t.income.kind_private_company],
          ["limited_company", t.income.kind_limited_company],
        ]}
      />
      <Field
        label={t.income.legalName}
        value={f.legal_name}
        maxLength={160}
        onChange={(e) => set({ legal_name: e.target.value })}
      />
      <Field
        label={t.income.iban}
        value={f.iban}
        maxLength={34}
        autoComplete="off"
        error={ibanBad ? t.income.ibanInvalid : undefined}
        onChange={(e) => set({ iban: e.target.value.toUpperCase() })}
      />
      {f.kind !== "limited_company" && (
        <Field
          label={t.income.identity}
          value={f.identity}
          inputMode="numeric"
          maxLength={11}
          autoComplete="off"
          onChange={(e) => set({ identity: e.target.value.replace(/\D/g, "") })}
        />
      )}
      {f.kind !== "personal" && (
        <Field
          label={t.income.taxOffice}
          value={f.tax_office}
          maxLength={80}
          onChange={(e) => set({ tax_office: e.target.value })}
        />
      )}
      {f.kind === "limited_company" && (
        <Field
          label={t.income.taxNumber}
          value={f.tax_number}
          inputMode="numeric"
          maxLength={10}
          onChange={(e) => set({ tax_number: e.target.value.replace(/\D/g, "") })}
        />
      )}
      <Field
        label={t.income.address}
        value={f.address}
        maxLength={240}
        onChange={(e) => set({ address: e.target.value })}
      />
      <Field
        label={t.income.city}
        value={f.city}
        maxLength={60}
        onChange={(e) => set({ city: e.target.value })}
      />
      <Checkbox checked={f.agree} onChange={(v) => set({ agree: v })}>
        {t.income.acceptTerms}
      </Checkbox>
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.income.secureNote}</span>
      {error && (
        <div
          role="alert"
          style={{
            padding: "12px 14px",
            borderRadius: 12,
            background: "var(--color-warning-bg)",
            color: "var(--color-warning-text)",
          }}
        >
          {error}
        </div>
      )}
      <div>
        <Button disabled={!ok} loading={busy} onClick={() => void save()}>
          {t.income.save}
        </Button>
      </div>
    </Card>
  );
}
