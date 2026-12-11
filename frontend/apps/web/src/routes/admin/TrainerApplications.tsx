import { unwrap } from "@forma/shared/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Field } from "../../components/Field/Field";
import { DeniedState, EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { branchLabel } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";

/** Admin review of trainer applications (the full admin shell comes with W10). */
export function TrainerApplications() {
  const t = useT();
  const { me } = useAuth();
  const [open, setOpen] = useState<string | null>(null);
  const isAdmin = !!me?.admin?.perms.includes("trainer_approve");
  const list = useQuery({
    queryKey: ["admin-applications"],
    enabled: isAdmin,
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/trainer-applications", { params: { query: { status: "pending" } } })),
  });
  if (!isAdmin)
    return (
      <section
        aria-label={t.trainer.adminTitle}
        style={{ display: "flex", flexDirection: "column", gap: 16 }}
      >
        <h1 style={{ fontSize: 40, letterSpacing: "-0.03em" }}>{t.trainer.adminTitle}</h1>
        <DeniedState />
      </section>
    );
  return (
    <section aria-label={t.trainer.adminTitle} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <h1 style={{ fontSize: 40, letterSpacing: "-0.03em" }}>{t.trainer.adminTitle}</h1>
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState onRetry={() => void list.refetch()} />
      ) : list.data.items.length === 0 ? (
        <EmptyState title={t.trainer.adminEmpty} />
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          {list.data.items.map((a) => (
            <li key={a.application_id}>
              <Card as="article">
                <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                  <strong style={{ fontWeight: 600, flex: 1 }}>
                    {a.legal_name} · {a.email}
                  </strong>
                  <Button
                    variant="secondary"
                    size="small"
                    onClick={() => setOpen(open === a.application_id ? null : a.application_id)}
                  >
                    {t.trainer.open}
                  </Button>
                </div>
                {open === a.application_id && <Detail id={a.application_id} />}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Detail({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const catalog = useCatalog();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["admin-application", id],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/admin/trainer-applications/{application_id}", {
          params: { path: { application_id: id } },
        }),
      ),
  });
  if (q.isPending) return <LoadingState />;
  if (q.isError) return <ErrorState onRetry={() => void q.refetch()} />;
  const a = q.data;

  async function openDoc(documentId: string) {
    const { data } = await api.GET(
      "/api/v1/admin/trainer-applications/{application_id}/documents/{document_id}",
      {
        params: { path: { application_id: id, document_id: documentId } },
        parseAs: "blob",
      },
    );
    if (data instanceof Blob) window.open(URL.createObjectURL(data), "_blank", "noopener");
  }

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/admin/trainer-applications/{application_id}/decision", {
          params: { path: { application_id: id } },
          body: { approve, reason: reason.trim() || null },
        }),
      );
      await qc.invalidateQueries({ queryKey: ["admin-applications"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setBusy(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <dl
        style={{
          margin: 0,
          display: "grid",
          gridTemplateColumns: "max-content 1fr",
          gap: "6px 16px",
          fontSize: 14,
        }}
      >
        <dt>{t.trainer.nationalId}</dt>
        <dd style={{ margin: 0 }}>{a.national_id ?? t.trainer.nationalIdPurged}</dd>
        <dt>{t.trainer.step2}</dt>
        <dd style={{ margin: 0 }}>
          {a.branches.map((b) => branchLabel(catalog.data, b)).join(", ")} · {a.experience_years}
        </dd>
        <dt>{t.trainer.city}</dt>
        <dd style={{ margin: 0 }}>
          {a.city ?? "—"} · {t.trainer[`place_${a.place as "online" | "in_person" | "both"}`]}
        </dd>
      </dl>
      <p style={{ margin: 0 }}>{a.bio}</p>
      <ul style={{ margin: 0, paddingLeft: 18 }}>
        {a.documents.map((d) => (
          <li key={d.document_id}>
            <button
              type="button"
              onClick={() => void openDoc(d.document_id)}
              style={{
                background: "none",
                border: 0,
                padding: 0,
                color: "var(--color-brand-text)",
                textDecoration: "underline",
                cursor: "pointer",
                font: "inherit",
              }}
            >
              {d.kind} · {d.title}
            </button>
          </li>
        ))}
      </ul>
      <Field
        label={t.trainer.rejectReason}
        value={reason}
        maxLength={400}
        onChange={(e) => setReason(e.target.value)}
      />
      {error && <div role="alert">{error}</div>}
      <div style={{ display: "flex", gap: 8 }}>
        <Button loading={busy} onClick={() => void decide(true)}>
          {t.trainer.approve}
        </Button>
        <Button variant="secondary" disabled={busy || !reason.trim()} onClick={() => void decide(false)}>
          {t.trainer.reject}
        </Button>
      </div>
    </div>
  );
}
