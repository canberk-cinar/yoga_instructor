import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import type { Bbox } from "../../components/MapView/MapView";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { branchLabel } from "../../lib/trainers";
import { TrainerPhoto } from "./TrainerPhoto";

/** Published trainers by field. */
function TrainerList() {
  const t = useT();
  const catalog = useCatalog();
  const [branch, setBranch] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["trainers", branch],
    queryFn: () => unwrap(api.GET("/api/v1/trainers", { params: { query: branch ? { branch } : {} } })),
  });
  return (
    <>
      <div
        style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
        role="group"
        aria-label={t.trainer.listTitle}
      >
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
        <EmptyState title={t.trainer.listEmpty} />
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
            gap: 16,
          }}
        >
          {list.data.map((p) => (
            <li key={p.user_id}>
              <Card as="article" style={{ height: "100%" }}>
                <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
                  <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} size={56} />
                  <div style={{ display: "flex", flexDirection: "column" }}>
                    <Link
                      to={`/trainers/${p.user_id}`}
                      style={{ fontWeight: 600, fontSize: 17, color: "inherit" }}
                    >
                      {p.display_name}
                    </Link>
                    <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                      {fill(t.trainer.experience, { n: p.experience_years })}
                      {p.city ? ` · ${p.city}` : ""}
                      {p.rating_avg ? ` · ★ ${p.rating_avg}` : ""}
                    </span>
                  </div>
                </div>
                {p.headline && <span style={{ fontSize: 14 }}>{p.headline}</span>}
                <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                  {p.branches.map((b) => branchLabel(catalog.data, b)).join(" · ")}
                </span>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

const MapView = lazy(() => import("../../components/MapView/MapView"));
const START: Bbox = [40.975, 29.0, 41.005, 29.06]; // Kadıköy
const CENTER: [number, number] = [29.03, 40.99];

/** Design: WebMap (gyms) + trainer list. */
export function Explore() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "trainers" ? "trainers" : "gyms";
  return (
    <Page
      title={t.booking.exploreTitle}
      heading={<Hero title={t.booking.exploreTitle} lead={t.booking.exploreLead} />}
    >
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <Segmented
          label={t.booking.exploreTitle}
          value={tab}
          onChange={(v) => setParams(v === "trainers" ? { tab: "trainers" } : {}, { replace: true })}
          options={[
            ["gyms", t.booking.tabGyms],
            ["trainers", t.booking.tabTrainers],
          ]}
        />
        <ButtonLink variant="secondary" to="/bookings">
          {t.booking.myBookings}
        </ButtonLink>
      </div>
      {tab === "gyms" ? <Gyms /> : <TrainerList />}
    </Page>
  );
}

function Gyms() {
  const t = useT();
  const [bbox, setBbox] = useState<Bbox>(START);
  const [selected, setSelected] = useState<string | null>(null);
  const gyms = useQuery({
    queryKey: ["gyms", bbox.map((x) => x.toFixed(3)).join(",")],
    placeholderData: keepPreviousData,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/gyms", { params: { query: { bbox: bbox.map((x) => x.toFixed(5)).join(",") } } }),
      ),
  });
  const list = useMemo(() => gyms.data ?? [], [gyms.data]);
  const points = useMemo(
    () => list.map((g) => ({ id: g.gym_id, name: g.name, lat: g.lat, lon: g.lon })),
    [list],
  );
  const onMove = useCallback((b: Bbox) => {
    // keep the request within the API's limit (one degree per side)
    const [s, w, n, e] = b;
    const cy = (s + n) / 2,
      cx = (w + e) / 2;
    setBbox([Math.max(s, cy - 0.49), Math.max(w, cx - 0.49), Math.min(n, cy + 0.49), Math.min(e, cx + 0.49)]);
  }, []);
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(0, 1fr) minmax(300px, 380px)",
        gap: 16,
        alignItems: "start",
      }}
    >
      <div style={{ height: 560, position: "relative" }}>
        <Suspense fallback={<LoadingState />}>
          <MapView
            points={points}
            selected={selected}
            onSelect={setSelected}
            onMove={onMove}
            center={CENTER}
            label={t.booking.mapLabel}
          />
        </Suspense>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 12, maxHeight: 560, overflow: "auto" }}>
        {selected ? <GymPanel id={selected} onClose={() => setSelected(null)} /> : null}
        <Card as="section" aria-label={t.booking.tabGyms}>
          <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }} aria-live="polite">
            {gyms.isError ? t.states.errorBody : fill(t.booking.gymsCount, { n: list.length })}
          </span>
          {list.length === 0 && !gyms.isPending ? (
            <p style={{ margin: 0 }}>{t.booking.gymsEmpty}</p>
          ) : (
            <ul
              style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column" }}
            >
              {list.map((g) => (
                <li key={g.gym_id} style={{ borderTop: "1px solid var(--color-line)" }}>
                  <button
                    type="button"
                    aria-pressed={selected === g.gym_id}
                    onClick={() => setSelected(g.gym_id)}
                    style={{
                      all: "unset",
                      boxSizing: "border-box",
                      width: "100%",
                      cursor: "pointer",
                      padding: "10px 4px",
                      display: "flex",
                      flexDirection: "column",
                      gap: 2,
                    }}
                  >
                    <strong style={{ fontWeight: 600 }}>{g.name}</strong>
                    <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                      {[
                        g.address ?? g.district,
                        g.trainers ? `${g.trainers} ${t.booking.tabTrainers.toLocaleLowerCase("tr")}` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.booking.attribution}</span>
        </Card>
      </div>
    </div>
  );
}

function GymPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT();
  const gym = useQuery({
    queryKey: ["gym", id],
    queryFn: () => unwrap(api.GET("/api/v1/gyms/{gym_id}", { params: { path: { gym_id: id } } })),
  });
  const trainers = useQueries({
    queries: (gym.data?.trainer_ids ?? []).map((tid) => ({
      queryKey: ["trainer", tid],
      queryFn: () =>
        unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: tid } } })),
    })),
  });
  if (gym.isPending) return <LoadingState />;
  if (gym.isError) return <ErrorState onRetry={() => void gym.refetch()} />;
  const g = gym.data;
  const site = g.tags.website ?? g.tags["contact:website"];
  return (
    <Card as="section" aria-labelledby="gym-h">
      <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
        <h2 id="gym-h" style={{ fontSize: 20, flex: 1 }}>
          {g.name}
        </h2>
        <Button variant="ghost" size="small" onClick={onClose} aria-label={t.booking.close}>
          ×
        </Button>
      </div>
      {g.address && <span style={{ fontSize: 14 }}>{g.address}</span>}
      {g.tags.opening_hours && (
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
          {t.booking.hours}: {g.tags.opening_hours}
        </span>
      )}
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", fontSize: 14 }}>
        <a
          href={`https://www.openstreetmap.org/directions?to=${g.lat}%2C${g.lon}`}
          target="_blank"
          rel="noopener noreferrer"
          style={{ color: "var(--color-brand-text)", fontWeight: 600 }}
        >
          {t.booking.directions}
        </a>
        {site && /^https?:\/\//.test(site) && (
          <a
            href={site}
            target="_blank"
            rel="noopener noreferrer nofollow"
            style={{ color: "var(--color-brand-text)" }}
          >
            {t.booking.website}
          </a>
        )}
      </div>
      <strong style={{ fontWeight: 600, fontSize: 15 }}>
        {fill(t.booking.trainersHere, { n: g.trainers })}
      </strong>
      {g.trainers === 0 ? (
        <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>{t.booking.noTrainersHere}</span>
      ) : (
        <ul style={{ margin: 0, paddingLeft: 18 }}>
          {trainers.map((q, i) =>
            q.data ? (
              <li key={q.data.user_id}>
                <Link to={`/trainers/${q.data.user_id}`}>{q.data.display_name}</Link>
              </li>
            ) : (
              <li key={i}>…</li>
            ),
          )}
        </ul>
      )}
    </Card>
  );
}
