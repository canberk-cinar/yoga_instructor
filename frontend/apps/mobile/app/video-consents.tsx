/** A member decides whether a trainer may publish a short video they appear in (revocable). */
import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../src/components/Button";
import { Notice } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Card } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import { Preview } from "../src/studio/Preview";

function Consents() {
  const t = useT();
  const c = t.shortsConsent;
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["shorts-consents"],
    queryFn: () => unwrap(api.GET("/api/v1/shorts/consents")),
  });

  async function decide(id: string, approve: boolean) {
    setBusy(id);
    setError(null);
    setNote(null);
    try {
      await unwrap(
        api.POST("/api/v1/shorts/consents/{consent_id}", {
          params: { path: { consent_id: id } },
          body: { approve },
        }),
      );
      setNote(approve ? c.approved : c.declined);
      await qc.invalidateQueries({ queryKey: ["shorts-consents"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Page title={c.title}>
      <Text tone="secondary">{c.lead}</Text>
      {error ? <Notice>{error}</Notice> : null}
      {note ? <Notice tone="ok">{note}</Notice> : null}
      {!q.data ? (
        <StateScreen kind={q.isError ? "error" : "loading"} compact onAction={() => void q.refetch()} />
      ) : !q.data.length ? (
        <StateScreen kind="empty" compact title={c.empty} body="" />
      ) : (
        q.data.map((r) => {
          const what = fill(c.from, { name: r.trainer_name, title: r.clip_title });
          return (
            <Card key={r.consent_id}>
              <Text variant="h3">{what}</Text>
              <Text variant="small" tone={r.status === "declined" ? "warning" : "secondary"}>
                {c[`status_${r.status as "pending"}`]}
              </Text>
              {r.video_url ? (
                <Preview path={r.video_url} label={r.clip_title} />
              ) : (
                <Text tone="secondary">{c.rendering}</Text>
              )}
              {r.status !== "approved" ? (
                <Button
                  label={c.approve}
                  a11yLabel={`${c.approve}: ${r.clip_title}`}
                  loading={busy === r.consent_id}
                  onPress={() => void decide(r.consent_id, true)}
                />
              ) : null}
              {r.status !== "declined" ? (
                <Button
                  label={r.status === "approved" ? c.withdraw : c.decline}
                  a11yLabel={`${r.status === "approved" ? c.withdraw : c.decline}: ${r.clip_title}`}
                  variant="secondary"
                  disabled={busy === r.consent_id}
                  onPress={() => void decide(r.consent_id, false)}
                />
              ) : null}
            </Card>
          );
        })
      )}
    </Page>
  );
}

export default function VideoConsentsScreen() {
  return (
    <RequireAccount>
      <Consents />
    </RequireAccount>
  );
}
