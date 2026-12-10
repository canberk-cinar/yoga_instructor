import { ApiError, unwrap } from "@forma/shared/api";
import type { CoachSlug } from "@forma/shared/tokens";
import { coach as coachColors } from "@forma/shared/tokens";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../components/Button/Button";
import { Card } from "../components/Card/Card";
import { Tag } from "../components/Chip/Chip";
import { CoachMark } from "../components/CoachMark/CoachMark";
import { Hero } from "../components/Hero/Hero";
import { Page } from "../components/Page/Page";
import { ErrorState, LoadingState } from "../components/StateScreen/StateScreen";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useT } from "../lib/i18n";

const isCoach = (slug: string): slug is CoachSlug => slug in coachColors;

/** WebCoaches: the coach catalog from GET /api/v1/coaches; choosing saves profile.coach. */
export function Coaches() {
  const t = useT();
  const query = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const auth = useAuth();
  const picked = auth.me?.profile.coach ?? null;
  const [saving, setSaving] = useState<string | null>(null);
  const [saveError, setSaveError] = useState(false);

  async function pick(slug: string) {
    setSaving(slug);
    setSaveError(false);
    try {
      auth.setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { coach: slug } })));
    } catch {
      setSaveError(true);
    } finally {
      setSaving(null);
    }
  }

  return (
    <Page title={t.coaches.title} heading={<Hero title={t.coaches.title} lead={t.coaches.lead} />}>
      {query.isPending && <LoadingState />}
      {query.isError && (
        <ErrorState
          onRetry={() => void query.refetch()}
          code={query.error instanceof ApiError ? query.error.requestId : null}
        />
      )}
      {query.data && (
        <div
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 16 }}
        >
          {query.data
            .filter((c) => isCoach(c.slug))
            .map((c) => {
              const slug = c.slug as CoachSlug;
              const selected = picked === slug;
              return (
                <Card
                  key={slug}
                  as="article"
                  coach={slug}
                  style={selected ? { borderWidth: 2, borderColor: coachColors[slug].strong } : undefined}
                >
                  <CoachMark who={slug} size={64} />
                  <div>
                    <h2 style={{ fontSize: 22, letterSpacing: "-0.015em" }}>{c.name}</h2>
                    <span style={{ fontSize: 14, fontWeight: 600, color: `var(--coach-${slug}-text)` }}>
                      {c.focus.tr}
                    </span>
                  </div>
                  <p style={{ margin: 0, color: "var(--color-text-body)" }}>{c.description.tr}</p>
                  {!c.ready && (
                    <span
                      style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 4 }}
                    >
                      <Tag tone="warning">{t.coaches.soon}</Tag>
                      <span style={{ fontSize: 12, color: `var(--coach-${slug}-text)` }}>
                        {t.coaches.soonNote}
                      </span>
                    </span>
                  )}
                  <Button
                    variant={selected ? "primary" : "secondary"}
                    style={{
                      marginTop: "auto",
                      ...(selected ? { background: coachColors[slug].strong } : {}),
                    }}
                    aria-pressed={selected}
                    loading={saving === slug}
                    onClick={() => void pick(slug)}
                  >
                    {selected ? t.coaches.picked : t.coaches.pick}
                  </Button>
                </Card>
              );
            })}
        </div>
      )}
      {saveError && <ErrorState body={t.onboarding.saveError} />}
      {picked && (
        <ButtonLink to="/chat" style={{ alignSelf: "flex-start" }}>
          {t.coaches.start}
        </ButtonLink>
      )}
    </Page>
  );
}
