import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Tag } from "../../components/Chip/Chip";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api, apiUrl } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Status = "pending" | "approved" | "declined";

/** A member decides whether a trainer may publish a short video they appear in (revocable). */
export function ShortsConsents() {
  const t = useT();
  const c = t.shortsConsent;
  const toast = useToast();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["shorts-consents"],
    queryFn: () => unwrap(api.GET("/api/v1/shorts/consents")),
  });
  async function decide(id: string, approve: boolean) {
    setBusy(id);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/shorts/consents/{consent_id}", {
          params: { path: { consent_id: id } },
          body: { approve },
        }),
      );
      toast(approve ? c.approved : c.declined);
      await qc.invalidateQueries({ queryKey: ["shorts-consents"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }
  return (
    <Page title={c.title} heading={<Hero title={c.title} lead={c.lead} />}>
      {error && <div role="alert">{error}</div>}
      {q.isPending ? (
        <LoadingState />
      ) : q.isError ? (
        <ErrorState onRetry={() => void q.refetch()} />
      ) : q.data.length === 0 ? (
        <EmptyState title={c.empty} />
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))",
            gap: 16,
          }}
        >
          {q.data.map((r) => (
            <li key={r.consent_id}>
              <Card as="article" aria-labelledby={`c-${r.consent_id}`}>
                <h2 id={`c-${r.consent_id}`} style={{ fontSize: 17 }}>
                  {fill(c.from, { name: r.trainer_name, title: r.clip_title })}
                </h2>
                <div>
                  <Tag
                    tone={r.status === "approved" ? "brand" : r.status === "declined" ? "warning" : undefined}
                  >
                    {c[`status_${r.status as Status}`]}
                  </Tag>
                </div>
                {r.video_url ? (
                  <video
                    src={apiUrl(r.video_url)}
                    controls
                    playsInline
                    preload="metadata"
                    aria-label={r.clip_title}
                    style={{
                      width: "100%",
                      aspectRatio: "9 / 16",
                      maxHeight: 420,
                      borderRadius: 12,
                      background: "#000",
                      objectFit: "cover",
                    }}
                  />
                ) : (
                  <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>{c.rendering}</span>
                )}
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {r.status !== "approved" && (
                    <Button
                      size="small"
                      loading={busy === r.consent_id}
                      onClick={() => void decide(r.consent_id, true)}
                    >
                      {c.approve}
                    </Button>
                  )}
                  {r.status !== "declined" && (
                    <Button
                      size="small"
                      variant="secondary"
                      disabled={busy === r.consent_id}
                      onClick={() => void decide(r.consent_id, false)}
                    >
                      {r.status === "approved" ? c.withdraw : c.decline}
                    </Button>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </Page>
  );
}
