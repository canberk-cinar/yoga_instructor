import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Tag } from "../../components/Chip/Chip";
import { Page } from "../../components/Page/Page";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api, apiUrl } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { branchLabel } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";
import { TrainerPhoto } from "./TrainerPhoto";

/** Design: WebPortfolio. Booking arrives with W6b; messaging works now. */
export function Portfolio() {
  const t = useT();
  const { trainerId } = useParams();
  const { me } = useAuth();
  const navigate = useNavigate();
  const catalog = useCatalog();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["trainer", trainerId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: trainerId! } } })),
  });
  if (q.isPending)
    return (
      <Page title={t.trainer.listTitle}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.trainer.listTitle}>
        <ErrorState onRetry={() => void q.refetch()} />
      </Page>
    );
  const p = q.data;
  const own = me?.user.user_id === p.user_id;
  const bookable: Record<string, number> = {};
  if ((p.place === "online" || p.place === "both") && p.price_online) bookable.online = p.price_online;
  if ((p.place === "in_person" || p.place === "both") && p.price_in_person)
    bookable.in_person = p.price_in_person;

  async function message() {
    setBusy(true);
    setError(null);
    try {
      const c = await unwrap(api.POST("/api/v1/conversations", { body: { trainer_id: p.user_id } }));
      void navigate(`/notifications?tab=messages&c=${c.conversation_id}`);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setBusy(false);
    }
  }

  const place = t.trainer[`place_${p.place as "online" | "in_person" | "both"}`];
  return (
    <Page title={p.display_name} heading={null}>
      <section
        aria-labelledby="pf-h"
        style={{
          background: "var(--color-brand-dark)",
          color: "#fff",
          borderRadius: 28,
          padding: "32px 36px",
          display: "flex",
          gap: 24,
          flexWrap: "wrap",
          alignItems: "center",
        }}
      >
        <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} size={112} />
        <div style={{ flex: 1, minWidth: 240, display: "flex", flexDirection: "column", gap: 8 }}>
          <h1 id="pf-h" style={{ fontSize: 40, letterSpacing: "-0.03em", lineHeight: 1.05 }}>
            {p.display_name}
          </h1>
          {p.headline && <span style={{ fontSize: 17, color: "rgba(255,255,255,0.8)" }}>{p.headline}</span>}
          <span style={{ fontSize: 14, color: "rgba(255,255,255,0.7)" }}>
            {fill(t.trainer.experience, { n: p.experience_years })} · {place}
            {p.city ? ` · ${p.city}` : ""}
          </span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {!own && (
            <Button variant="onHero" loading={busy} onClick={() => void message()}>
              {t.trainer.message}
            </Button>
          )}
          {!own && Object.keys(bookable).length > 0 ? (
            <ButtonLink variant="secondary" to={`/trainers/${p.user_id}/book`}>
              {t.trainer.book}
            </ButtonLink>
          ) : (
            !own && (
              <Button variant="secondary" disabled>
                {t.trainer.bookSoon}
              </Button>
            )
          )}
        </div>
      </section>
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
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {p.branches.map((b) => (
          <Tag key={b} category="yoga">
            {branchLabel(catalog.data, b)}
          </Tag>
        ))}
      </div>
      {p.bio && (
        <Card as="section" aria-labelledby="about-h">
          <h2 id="about-h" style={{ fontSize: 20 }}>
            {t.trainer.about}
          </h2>
          <p style={{ margin: 0, whiteSpace: "pre-line" }}>{p.bio}</p>
        </Card>
      )}
      {(p.rating_count > 0 || Object.keys(bookable).length > 0 || p.gyms.length > 0) && (
        <Card as="section" aria-label={t.booking.bookTitle}>
          {p.rating_avg !== null && p.rating_avg !== undefined && (
            <strong style={{ fontWeight: 600 }}>
              {fill(t.booking.ratingLine, { avg: p.rating_avg, count: p.rating_count, lessons: p.lessons })}
            </strong>
          )}
          {Object.entries(bookable).map(([m, price]) => (
            <span key={m}>
              {t.booking[`mode_${m as "online"}`]} · {fill(t.booking.price, { n: price })}
            </span>
          ))}
          {p.gyms.length > 0 && <span style={{ fontSize: 14 }}>{p.gyms.map((g) => g.name).join(" · ")}</span>}
        </Card>
      )}
      {p.certificates.length > 0 && (
        <Card as="section" aria-labelledby="cert-h">
          <h2 id="cert-h" style={{ fontSize: 20 }}>
            {t.trainer.certificates}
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
            {p.certificates.map((c) => (
              <li key={c} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <span>{c}</span>
                <Tag tone="brand">{t.trainer.verified}</Tag>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {p.shorts && p.shorts.length > 0 && (
        <Card as="section" aria-labelledby="shorts-h">
          <h2 id="shorts-h" style={{ fontSize: 20 }}>
            {t.trainer.shortsTitle}
          </h2>
          <ul
            style={{
              margin: 0,
              padding: 0,
              listStyle: "none",
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))",
              gap: 12,
            }}
          >
            {p.shorts.map((v) => (
              <li key={v.clip_id} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <video
                  src={apiUrl(v.video_url)}
                  controls
                  playsInline
                  preload="none"
                  aria-label={v.title}
                  style={{
                    width: "100%",
                    aspectRatio: "9 / 16",
                    borderRadius: 12,
                    background: "#000",
                    objectFit: "cover",
                  }}
                />
                <span style={{ fontSize: 14, fontWeight: 600 }}>{v.title}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Reviews id={p.user_id} />
    </Page>
  );
}

function Reviews({ id }: { id: string }) {
  const t = useT();
  const q = useQuery({
    queryKey: ["reviews", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/trainers/{trainer_id}/reviews", { params: { path: { trainer_id: id } } })),
  });
  if (!q.data) return null;
  return (
    <Card as="section" aria-labelledby="rv-h">
      <h2 id="rv-h" style={{ fontSize: 20 }}>
        {t.booking.reviews}
      </h2>
      {q.data.items.length === 0 ? (
        <span style={{ color: "var(--color-text-secondary)" }}>{t.booking.reviewsEmpty}</span>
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
          {q.data.items.map((r) => (
            <li key={r.review_id} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <span>
                <span aria-label={fill(t.booking.star, { n: r.rating })} style={{ color: "#C99A00" }}>
                  {"★".repeat(r.rating)}
                </span>{" "}
                <strong style={{ fontWeight: 600 }}>{r.author}</strong>
              </span>
              {r.comment && <span style={{ fontSize: 14 }}>{r.comment}</span>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
