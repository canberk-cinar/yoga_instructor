import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useState } from "react";
import { Navigate } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Checkbox, Segmented, Stepper } from "../../components/Form/Form";
import { Page } from "../../components/Page/Page";
import { Upload } from "../../components/Upload/Upload";
import { LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { multipart, validNationalId } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";

type Kind = "id_front" | "id_back" | "certificate";
interface Doc {
  document_id: string;
  kind: string;
  title: string;
}
type Place = "online" | "in_person" | "both";

/** Design: TrainerApplication (identity → expertise → profile → terms → received). */
export function Apply() {
  const t = useT();
  const auth = useAuth();
  const already = auth.me?.trainer.status === "pending" || auth.me?.trainer.status === "approved";
  const catalog = useCatalog();
  const [i, setI] = useState(0);
  const [legalName, setLegalName] = useState(auth.me?.user.display_name ?? "");
  const [nationalId, setNationalId] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [fields, setFields] = useState<string[]>([]);
  const [years, setYears] = useState(3);
  const [certTitle, setCertTitle] = useState("");
  const [bio, setBio] = useState("");
  const [city, setCity] = useState("");
  const [place, setPlace] = useState<Place>("online");
  const [agree, setAgree] = useState({ terms: false, data: false, conduct: false });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const steps = [
    [t.trainer.step1Title, t.trainer.step1Lead],
    [t.trainer.step2Title, t.trainer.step2Lead],
    [t.trainer.step3Title, t.trainer.step3Lead],
    [t.trainer.step4Title, t.trainer.step4Lead],
  ] as const;
  const doc = (k: Kind) => docs.find((d) => d.kind === k);
  const certs = docs.filter((d) => d.kind === "certificate");
  const idOk =
    legalName.trim().length >= 3 && validNationalId(nationalId) && !!doc("id_front") && !!doc("id_back");
  const canNext = [
    idOk,
    fields.length > 0 && certs.length > 0,
    bio.trim().length >= 20,
    agree.terms && agree.data && agree.conduct,
  ][i];

  async function upload(kind: Kind, file: File | undefined) {
    if (!file) return;
    setBusy(kind);
    setError(null);
    try {
      const form = new FormData();
      form.append("kind", kind);
      form.append("file", file);
      if (kind === "certificate" && certTitle.trim()) form.append("title", certTitle.trim());
      const d = await unwrap(
        api.POST("/api/v1/trainer/application/documents", { body: form as never, ...multipart }),
      );
      const old = kind === "certificate" ? undefined : doc(kind);
      if (old)
        void api.DELETE("/api/v1/trainer/application/documents/{document_id}", {
          params: { path: { document_id: old.document_id } },
        });
      setDocs((ds) => [...ds.filter((x) => x !== old), d]);
      setCertTitle("");
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }

  async function remove(d: Doc) {
    await api.DELETE("/api/v1/trainer/application/documents/{document_id}", {
      params: { path: { document_id: d.document_id } },
    });
    setDocs((ds) => ds.filter((x) => x !== d));
  }

  async function submit() {
    setBusy("submit");
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/application", {
          body: {
            legal_name: legalName.trim(),
            national_id: nationalId,
            branches: fields,
            experience_years: years,
            bio: bio.trim(),
            place,
            city: city.trim() || null,
            document_ids: docs.map((d) => d.document_id),
            accept_terms: true,
            accept_data: true,
            accept_conduct: true,
          },
        }),
      );
      await auth.reload(); // me.trainer → pending: the trainer gate shows the status
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }

  const fileInput = (kind: Kind, label: string) => (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 12,
        padding: 14,
        border: "1px dashed var(--color-line-input)",
        borderRadius: 16,
      }}
    >
      <span style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <strong style={{ fontWeight: 600 }}>{label}</strong>
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
          {kind !== "certificate" && doc(kind)
            ? `${t.trainer.uploaded} · ${doc(kind)!.title}`
            : t.trainer.certHint}
        </span>
      </span>
      <Upload
        label={label}
        text={doc(kind) && kind !== "certificate" ? t.trainer.replace : t.trainer.upload}
        accept="application/pdf,image/jpeg,image/png"
        disabled={busy !== null}
        onFile={(f) => void upload(kind, f)}
      />
    </div>
  );

  if (already) return <Navigate to="/trainer" replace />;
  if (catalog.isPending)
    return (
      <Page title={t.trainer.kicker}>
        <LoadingState />
      </Page>
    );
  const [title, lead] = steps[i]!;
  return (
    <Page title={t.trainer.kicker} heading={null}>
      <Card as="section" aria-labelledby="apply-h" style={{ maxWidth: 720, width: "100%", margin: "0 auto" }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: "var(--color-brand-text)" }}>
          {fill(t.trainer.stepOf, { n: i + 1, total: steps.length })}
        </span>
        <div
          role="progressbar"
          aria-label={fill(t.trainer.stepOf, { n: i + 1, total: steps.length })}
          aria-valuemin={1}
          aria-valuemax={steps.length}
          aria-valuenow={i + 1}
          style={{ height: 6, borderRadius: 999, background: "var(--color-line)", overflow: "hidden" }}
        >
          <div
            style={{
              width: `${((i + 1) / steps.length) * 100}%`,
              height: "100%",
              background: "var(--color-brand)",
            }}
          />
        </div>
        <h1 id="apply-h" style={{ fontSize: 28 }}>
          {title}
        </h1>
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{lead}</p>

        {i === 0 && (
          <>
            <Field
              label={t.trainer.legalName}
              value={legalName}
              maxLength={120}
              autoComplete="name"
              onChange={(e) => setLegalName(e.target.value)}
            />
            <Field
              label={t.trainer.nationalId}
              value={nationalId}
              inputMode="numeric"
              maxLength={11}
              autoComplete="off"
              error={
                nationalId.length === 11 && !validNationalId(nationalId)
                  ? t.trainer.nationalIdInvalid
                  : undefined
              }
              onChange={(e) => setNationalId(e.target.value.replace(/\D/g, ""))}
            />
            {fileInput("id_front", t.trainer.idFront)}
            {fileInput("id_back", t.trainer.idBack)}
            <p style={{ margin: 0, fontSize: 13, color: "var(--color-text-secondary)" }}>
              {t.trainer.idNote}
            </p>
          </>
        )}

        {i === 1 && (
          <>
            <fieldset
              style={{ border: 0, padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 10 }}
            >
              <legend style={{ fontWeight: 600, marginBottom: 8 }}>
                {fill(t.trainer.fields, { n: fields.length })}
              </legend>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {catalog.data?.branches.map((b) => (
                  <Chip
                    key={b.slug}
                    selected={fields.includes(b.slug)}
                    onClick={() =>
                      setFields((f) =>
                        f.includes(b.slug)
                          ? f.filter((x) => x !== b.slug)
                          : f.length < 12
                            ? [...f, b.slug]
                            : f,
                      )
                    }
                  >
                    {b.tr}
                  </Chip>
                ))}
              </div>
            </fieldset>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ fontWeight: 600 }}>{t.trainer.years}</span>
              <Stepper label={t.trainer.years} value={years} min={0} max={60} onChange={setYears} />
            </div>
            <span style={{ fontWeight: 600 }}>{t.trainer.certs}</span>
            {certs.length === 0 ? (
              <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
                {t.trainer.certsEmpty}
              </span>
            ) : (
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
                {certs.map((c) => (
                  <li key={c.document_id} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ flex: 1 }}>{c.title}</span>
                    <Button variant="ghost" size="small" onClick={() => void remove(c)}>
                      {t.trainer.remove}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            <Field
              label={t.trainer.certTitle}
              value={certTitle}
              maxLength={120}
              onChange={(e) => setCertTitle(e.target.value)}
            />
            {fileInput("certificate", t.trainer.addCert)}
          </>
        )}

        {i === 2 && (
          <>
            <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontWeight: 600 }}>{fill(t.trainer.bio, { n: bio.length })}</span>
              <textarea
                value={bio}
                maxLength={400}
                rows={5}
                onChange={(e) => setBio(e.target.value)}
                style={{
                  font: "inherit",
                  padding: 12,
                  borderRadius: 12,
                  border: "1px solid var(--color-line-input)",
                  background: "var(--color-card)",
                  color: "inherit",
                }}
              />
              <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.trainer.bioHint}</span>
            </label>
            <Field
              label={t.trainer.city}
              value={city}
              maxLength={60}
              onChange={(e) => setCity(e.target.value)}
            />
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <span style={{ fontWeight: 600 }}>{t.trainer.place}</span>
              <Segmented
                label={t.trainer.place}
                value={place}
                onChange={setPlace}
                options={[
                  ["online", t.trainer.place_online],
                  ["in_person", t.trainer.place_in_person],
                  ["both", t.trainer.place_both],
                ]}
              />
            </div>
          </>
        )}

        {i === 3 && (
          <>
            <div style={{ background: "var(--color-subtle)", borderRadius: 16, padding: 16 }}>
              <strong style={{ fontWeight: 600 }}>{t.trainer.termsTitle}</strong>
              <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 14 }}>
                <li>{t.trainer.terms1}</li>
                <li>{t.trainer.terms2}</li>
                <li>{t.trainer.terms3}</li>
              </ul>
            </div>
            <Checkbox checked={agree.terms} onChange={(v) => setAgree((a) => ({ ...a, terms: v }))}>
              {t.trainer.acceptTerms}
            </Checkbox>
            <Checkbox checked={agree.data} onChange={(v) => setAgree((a) => ({ ...a, data: v }))}>
              {t.trainer.acceptData}
            </Checkbox>
            <Checkbox checked={agree.conduct} onChange={(v) => setAgree((a) => ({ ...a, conduct: v }))}>
              {t.trainer.acceptConduct}
            </Checkbox>
          </>
        )}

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
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          {i > 0 && (
            <Button variant="ghost" onClick={() => setI(i - 1)}>
              {t.trainer.back}
            </Button>
          )}
          {i < steps.length - 1 ? (
            <Button disabled={!canNext || busy !== null} onClick={() => setI(i + 1)}>
              {t.trainer.next}
            </Button>
          ) : (
            <Button disabled={!canNext} loading={busy === "submit"} onClick={() => void submit()}>
              {t.trainer.submit}
            </Button>
          )}
        </div>
      </Card>
    </Page>
  );
}
