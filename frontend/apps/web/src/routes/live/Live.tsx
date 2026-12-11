import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip, Tag } from "../../components/Chip/Chip";
import { Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { roomOpen } from "../../lib/live";
import { goToCheckout } from "../../lib/payments";
import { branchLabel } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";
import { when } from "../booking/Bookings";

type Cls = {
  class_id: string;
  trainer_id: string;
  trainer_name: string;
  title: string;
  branch: string;
  level: string;
  mode: string;
  gym: { name: string } | null;
  starts_at: string;
  minutes: number;
  capacity: number;
  min_participants: number;
  price: number;
  status: string;
  enrolled: number;
  waitlisted: number;
  my_status: "enrolled" | "waitlisted" | null;
  my_paid: boolean;
  room_open: boolean;
};

/** Design: WebLive / LiveCatalog. Group classes plus the member's own classes and online lessons. */
export function Live() {
  const t = useT();
  const catalog = useCatalog();
  const [branch, setBranch] = useState<string | null>(null);
  const [mode, setMode] = useState<"all" | "online" | "in_person">("all");
  const list = useQuery({
    queryKey: ["classes", branch, mode],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/classes", {
          params: { query: { ...(branch ? { branch } : {}), ...(mode !== "all" ? { mode } : {}) } },
        }),
      ),
  });
  return (
    <Page title={t.live.title} heading={<Hero title={t.live.title} lead={t.live.lead} />}>
      <Mine />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
        <Segmented
          label={t.live.mode}
          value={mode}
          onChange={setMode}
          options={[
            ["all", t.live.allModes],
            ["online", t.booking.mode_online],
            ["in_person", t.booking.mode_in_person],
          ]}
        />
      </div>
      <div role="group" aria-label={t.live.branch} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <Chip selected={branch === null} onClick={() => setBranch(null)}>
          {t.trainer.allBranches}
        </Chip>
        {catalog.data?.branches.map((b) => (
          <Chip key={b.slug} selected={branch === b.slug} onClick={() => setBranch(b.slug)}>
            {b.tr}
          </Chip>
        ))}
      </div>
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState onRetry={() => void list.refetch()} />
      ) : list.data.length === 0 ? (
        <EmptyState title={t.live.empty} />
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))",
            gap: 16,
          }}
        >
          {list.data.map((c) => (
            <li key={c.class_id}>
              <ClassCard c={c as Cls} />
            </li>
          ))}
        </ul>
      )}
      <p style={{ margin: 0, fontSize: 13, color: "var(--color-text-secondary)" }}>{t.live.payNote}</p>
    </Page>
  );
}

function ClassCard({ c }: { c: Cls }) {
  const t = useT();
  const qc = useQueryClient();
  const toast = useToast();
  const catalog = useCatalog();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const full = c.enrolled >= c.capacity;

  const [paying, setPaying] = useState(false);
  async function pay() {
    setPaying(true);
    setError(null);
    try {
      const co = await unwrap(
        api.POST("/api/v1/payments/class/{class_id}", { params: { path: { class_id: c.class_id } } }),
      );
      goToCheckout(co.page_url);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
      setPaying(false);
    }
  }

  async function act(what: "enroll" | "leave") {
    setBusy(true);
    setError(null);
    try {
      if (what === "enroll") {
        const r = await unwrap(
          api.POST("/api/v1/classes/{class_id}/enroll", { params: { path: { class_id: c.class_id } } }),
        );
        toast(r.status === "enrolled" ? t.live.enrolled : t.live.waitlisted);
      } else {
        await unwrap(
          api.POST("/api/v1/classes/{class_id}/leave", { params: { path: { class_id: c.class_id } } }),
        );
      }
      await qc.invalidateQueries({ queryKey: ["classes"] });
      await qc.invalidateQueries({ queryKey: ["my-classes"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="article" aria-labelledby={`c-${c.class_id}`} style={{ height: "100%" }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <Tag category="live">
          {c.mode === "online" ? t.booking.mode_online : (c.gym?.name ?? t.booking.mode_in_person)}
        </Tag>
        <Tag>{t.live[`level_${c.level as "all"}`]}</Tag>
      </div>
      <h2 id={`c-${c.class_id}`} style={{ fontSize: 20 }}>
        {c.title}
      </h2>
      <span style={{ fontSize: 14 }}>
        <Link to={`/trainers/${c.trainer_id}`}>{c.trainer_name}</Link> · {branchLabel(catalog.data, c.branch)}
      </span>
      <span style={{ fontSize: 14 }}>
        {when(c.starts_at)} · {c.minutes} dk
      </span>
      <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
        {fill(t.live.spots, { n: c.enrolled, cap: c.capacity })}
        {c.waitlisted ? ` · ${fill(t.live.waitlist, { n: c.waitlisted })}` : ""} ·{" "}
        {fill(t.live.minNote, { n: c.min_participants })}
      </span>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: "auto", flexWrap: "wrap" }}>
        <strong style={{ fontWeight: 600, flex: 1 }}>
          {c.price ? fill(t.live.perPerson, { n: c.price }) : t.live.free}
        </strong>
        {c.my_status ? (
          <>
            <Tag tone={c.my_status === "enrolled" ? "brand" : "warning"}>
              {c.my_status === "enrolled" ? t.live.enrolled : t.live.waitlisted}
            </Tag>
            <Button size="small" variant="ghost" loading={busy} onClick={() => void act("leave")}>
              {t.live.leave}
            </Button>
          </>
        ) : (
          <Button size="small" loading={busy} onClick={() => void act("enroll")}>
            {full ? t.live.joinWaitlist : t.live.enroll}
          </Button>
        )}
      </div>
      {c.my_status === "enrolled" && !c.my_paid && c.price > 0 && (
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <Button size="small" loading={paying} onClick={() => void pay()}>
            {fill(t.pay.pay, { n: c.price })}
          </Button>
          <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.pay.payDeadline}</span>
        </div>
      )}
      {c.my_paid && c.price > 0 && <Tag tone="brand">{t.pay.paid}</Tag>}
      {error && <div role="alert">{error}</div>}
    </Card>
  );
}

/** The member's classes and confirmed online lessons, with the room button when it is open. */
function Mine() {
  const t = useT();
  const classes = useQuery({
    queryKey: ["my-classes"],
    queryFn: () => unwrap(api.GET("/api/v1/classes/mine")),
  });
  const bookings = useQuery({
    queryKey: ["bookings", "member"],
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "member" } } })),
  });
  const upcomingClasses = (classes.data ?? []).filter((c) => c.status === "scheduled");
  const lessons = (bookings.data ?? []).filter(
    (b) => b.status === "confirmed" && b.mode === "online" && !b.ended,
  );
  if (upcomingClasses.length === 0 && lessons.length === 0) return null;
  return (
    <Card as="section" aria-labelledby="mine-h">
      <h2 id="mine-h" style={{ fontSize: 20 }}>
        {t.live.mine}
      </h2>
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
        {upcomingClasses.map((c) => (
          <li key={c.class_id} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ flex: 1 }}>
              <strong style={{ fontWeight: 600 }}>{c.title}</strong> · {when(c.starts_at)} ·{" "}
              {c.my_status === "waitlisted" ? t.live.waitlisted : c.trainer_name}
            </span>
            {c.mode === "online" &&
              c.my_status === "enrolled" &&
              (c.room_open ? (
                <ButtonLink size="small" to={`/room/class/${c.class_id}`}>
                  {t.live.enter}
                </ButtonLink>
              ) : (
                <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.live.roomSoon}</span>
              ))}
          </li>
        ))}
        {lessons.map((b) => (
          <li key={b.booking_id} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ flex: 1 }}>
              <strong style={{ fontWeight: 600 }}>{b.other_name}</strong> · {when(b.starts_at)} ·{" "}
              {t.booking.mode_online}
            </span>
            {roomOpen(b.starts_at, b.minutes) ? (
              <ButtonLink size="small" to={`/room/booking/${b.booking_id}`}>
                {t.live.enter}
              </ButtonLink>
            ) : (
              <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.live.roomSoon}</span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
