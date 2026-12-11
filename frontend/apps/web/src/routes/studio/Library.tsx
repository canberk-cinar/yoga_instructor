import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip, Tag } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Level = "all" | "beginner" | "intermediate" | "advanced";
export type Lesson = {
  lesson_id: string;
  status: string;
  owned: boolean;
  library: boolean;
  branch: string;
  variant: string | null;
  level: string;
  minutes: number;
  place: string;
  title: string;
  blurb: string;
  blocks: { name: string; minutes: number; moves: { name: string; dose: string }[] }[];
  notice: boolean;
  based_on: string | null;
};

/** Design: WebLessonLibrary: browse the ready-made lessons; "Derslerim" lists the trainer's own. */
export function Library() {
  const t = useT();
  const catalog = useCatalog();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "mine" ? "mine" : "library";
  const [branch, setBranch] = useState("yoga");
  const [level, setLevel] = useState<"any" | Level>("any");
  const [max, setMax] = useState(0);
  const [q, setQ] = useState("");
  const list = useQuery({
    queryKey: ["library", branch, level, max, q],
    enabled: tab === "library",
    placeholderData: keepPreviousData,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/lessons/library", {
          params: {
            query: {
              ...(q.trim() ? { q: q.trim() } : { branch }),
              ...(level !== "any" ? { level } : {}),
              ...(max ? { max_minutes: max } : {}),
              limit: 50,
            },
          },
        }),
      ),
  });
  const mine = useQuery({
    queryKey: ["my-lessons"],
    enabled: tab === "mine",
    queryFn: () => unwrap(api.GET("/api/v1/trainer/lessons")),
  });
  const total = list.data ? Object.values(list.data.counts).reduce((a, b) => a + b, 0) : 0;
  return (
    <Page title={t.studio.libTitle} heading={<Hero title={t.studio.libTitle} lead={t.studio.libLead} />}>
      <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <Segmented
          label={t.studio.libTitle}
          value={tab}
          onChange={(v) => setParams(v === "mine" ? { tab: "mine" } : {}, { replace: true })}
          options={[
            ["library", t.studio.tabLibrary],
            ["mine", t.studio.tabMine],
          ]}
        />
        {list.data && tab === "library" && (
          <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
            {fill(t.studio.libStats, { b: Object.keys(list.data.counts).length, n: total })}
          </span>
        )}
      </div>
      {tab === "mine" ? (
        mine.isPending ? (
          <LoadingState />
        ) : mine.isError ? (
          <ErrorState onRetry={() => void mine.refetch()} />
        ) : mine.data.length === 0 ? (
          <EmptyState title={t.studio.mineEmpty} />
        ) : (
          <Grid items={mine.data as unknown as Lesson[]} />
        )
      ) : (
        <>
          <div
            role="group"
            aria-label={t.trainer.listTitle}
            style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
          >
            {catalog.data?.branches.map((b) => (
              <Chip
                key={b.slug}
                selected={branch === b.slug && !q.trim()}
                onClick={() => {
                  setBranch(b.slug);
                  setQ("");
                }}
              >
                {b.tr} {list.data?.counts[b.slug] ? `· ${list.data.counts[b.slug]}` : ""}
              </Chip>
            ))}
          </div>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
            <Segmented
              label={t.live.level}
              value={level}
              onChange={setLevel}
              options={[
                ["any", t.studio.allLevels],
                ["beginner", t.studio.level_beginner],
                ["intermediate", t.studio.level_intermediate],
                ["advanced", t.studio.level_advanced],
              ]}
            />
            <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{t.live.minutes}</span>
              <select
                value={max}
                onChange={(e) => setMax(Number(e.target.value))}
                style={{ height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" }}
              >
                <option value={0}>{t.studio.anyLength}</option>
                {[30, 45, 60].map((m) => (
                  <option key={m} value={m}>
                    {fill(t.studio.upTo, { n: m })}
                  </option>
                ))}
              </select>
            </label>
            <Field label={t.studio.search} value={q} maxLength={80} onChange={(e) => setQ(e.target.value)} />
          </div>
          {list.isPending ? (
            <LoadingState />
          ) : list.isError ? (
            <ErrorState onRetry={() => void list.refetch()} />
          ) : list.data.items.length === 0 ? (
            <EmptyState title={t.studio.empty} />
          ) : (
            <Grid items={list.data.items as unknown as Lesson[]} />
          )}
        </>
      )}
    </Page>
  );
}

function Grid({ items }: { items: Lesson[] }) {
  const t = useT();
  return (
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
      {items.map((l) => (
        <li key={l.lesson_id}>
          <Card as="article" aria-labelledby={`l-${l.lesson_id}`} style={{ height: "100%" }}>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <Tag category="yoga">{t.studio[`level_${l.level as Level}`]}</Tag>
              <Tag>{fill(t.studio.minutes, { n: l.minutes })}</Tag>
              {l.library && (
                <Tag tone={l.status === "approved" ? "brand" : "warning"}>
                  {l.status === "approved" ? t.studio.approved : t.studio.draft}
                </Tag>
              )}
            </div>
            <h2 id={`l-${l.lesson_id}`} style={{ fontSize: 18 }}>
              {l.title}
            </h2>
            <span style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>{l.blurb}</span>
            <Link
              to={`/trainer/library/${l.lesson_id}`}
              style={{ marginTop: "auto", fontWeight: 600, color: "var(--color-brand-text)" }}
            >
              {t.studio.open} →
            </Link>
          </Card>
        </li>
      ))}
    </ul>
  );
}

/** A lesson's plan; library lessons can be converted, own lessons edited. */
export function LessonDetail() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { lessonId } = useParams();
  const q = useQuery({
    queryKey: ["lesson", lessonId],
    queryFn: () =>
      unwrap(api.GET("/api/v1/lessons/{lesson_id}", { params: { path: { lesson_id: lessonId! } } })),
  });
  const [draft, setDraft] = useState<Lesson | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (q.isPending)
    return (
      <Page title={t.studio.libTitle}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.studio.libTitle}>
        <ErrorState onRetry={() => void q.refetch()} />
      </Page>
    );
  const l = (draft ?? q.data) as Lesson;
  const editing = draft !== null;

  async function run(fn: () => Promise<unknown>, note: string, after?: (x: Lesson) => void) {
    setBusy(true);
    setError(null);
    try {
      const res = (await fn()) as Lesson;
      toast(note);
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
      after?.(res);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }
  const setBlocks = (blocks: Lesson["blocks"]) => setDraft({ ...l, blocks });

  return (
    <Page title={l.title} heading={null}>
      <Link
        to={l.library ? "/trainer/library" : "/trainer/library?tab=mine"}
        style={{ fontSize: 14, color: "var(--color-text-secondary)" }}
      >
        ‹ {t.studio.back}
      </Link>
      <Card as="article" aria-labelledby="ld-h">
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <Tag category="yoga">{t.studio[`level_${l.level as Level}`]}</Tag>
          <Tag>{fill(t.studio.minutes, { n: l.minutes })}</Tag>
          <Tag>{t.studio[`place_${l.place as "both"}`]}</Tag>
          {l.library && (
            <Tag tone={l.status === "approved" ? "brand" : "warning"}>
              {l.status === "approved" ? t.studio.approved : t.studio.draft}
            </Tag>
          )}
        </div>
        {editing ? (
          <Field
            label={t.studio.titleLabel}
            value={l.title}
            maxLength={120}
            onChange={(e) => setDraft({ ...l, title: e.target.value })}
          />
        ) : (
          <h1 id="ld-h" style={{ fontSize: 32, letterSpacing: "-0.02em" }}>
            {l.title}
          </h1>
        )}
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{l.blurb}</p>
        {l.notice && (
          <p
            role="note"
            style={{
              margin: 0,
              padding: "10px 12px",
              borderRadius: 12,
              background: "var(--color-warning-bg)",
              color: "var(--color-warning-text)",
            }}
          >
            {t.studio.notice}
          </p>
        )}
        {l.blocks.map((b, bi) => (
          <section
            key={bi}
            aria-label={b.name}
            style={{
              borderTop: "1px solid var(--color-line)",
              paddingTop: 12,
              display: "flex",
              flexDirection: "column",
              gap: 6,
            }}
          >
            <h2 style={{ fontSize: 17 }}>
              {b.name} · {fill(t.studio.minutes, { n: b.minutes })}
            </h2>
            <ul
              style={{
                margin: 0,
                padding: 0,
                listStyle: "none",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              {b.moves.map((m, mi) => (
                <li key={mi} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 15 }}>
                  <span style={{ flex: 1 }}>{m.name}</span>
                  <span style={{ color: "var(--color-text-secondary)" }}>{m.dose}</span>
                  {editing && (
                    <Button
                      size="small"
                      variant="ghost"
                      aria-label={`${t.studio.removeMove}: ${m.name}`}
                      onClick={() =>
                        setBlocks(
                          l.blocks.map((x, i) =>
                            i === bi ? { ...x, moves: x.moves.filter((_, j) => j !== mi) } : x,
                          ),
                        )
                      }
                    >
                      ×
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            {editing && (
              <AddMove
                onAdd={(m) =>
                  setBlocks(l.blocks.map((x, i) => (i === bi ? { ...x, moves: [...x.moves, m] } : x)))
                }
              />
            )}
          </section>
        ))}
        {error && <div role="alert">{error}</div>}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {l.library && (
            <Button
              loading={busy}
              onClick={() =>
                void run(
                  () =>
                    unwrap(
                      api.POST("/api/v1/lessons/{lesson_id}/copy", {
                        params: { path: { lesson_id: l.lesson_id } },
                      }),
                    ),
                  t.studio.converted,
                  (x) => void navigate(`/trainer/library/${x.lesson_id}`),
                )
              }
            >
              {t.studio.convert}
            </Button>
          )}
          {l.owned && !editing && (
            <Button variant="secondary" onClick={() => setDraft(l)}>
              {t.studio.edit}
            </Button>
          )}
          {l.owned && editing && (
            <Button
              loading={busy}
              onClick={() =>
                void run(
                  () =>
                    unwrap(
                      api.PATCH("/api/v1/trainer/lessons/{lesson_id}", {
                        params: { path: { lesson_id: l.lesson_id } },
                        body: { title: l.title, blocks: l.blocks },
                      }),
                    ),
                  t.studio.saved,
                  (x) => {
                    setDraft(null);
                    qc.setQueryData(["lesson", lessonId], x);
                  },
                )
              }
            >
              {t.studio.save}
            </Button>
          )}
          {l.owned && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() =>
                void run(
                  async () => {
                    await api.DELETE("/api/v1/trainer/lessons/{lesson_id}", {
                      params: { path: { lesson_id: l.lesson_id } },
                    });
                    return l;
                  },
                  t.studio.deleted,
                  () => void navigate("/trainer/library?tab=mine"),
                )
              }
            >
              {t.studio.delete}
            </Button>
          )}
        </div>
      </Card>
    </Page>
  );
}

function AddMove({ onAdd }: { onAdd: (m: { name: string; dose: string }) => void }) {
  const t = useT();
  const [name, setName] = useState("");
  const [dose, setDose] = useState("");
  return (
    <div style={{ display: "flex", gap: 8, alignItems: "flex-end", flexWrap: "wrap" }}>
      <Field
        label={t.studio.moveName}
        value={name}
        maxLength={80}
        onChange={(e) => setName(e.target.value)}
      />
      <Field label={t.studio.dose} value={dose} maxLength={40} onChange={(e) => setDose(e.target.value)} />
      <Button
        size="small"
        variant="secondary"
        disabled={!name.trim()}
        onClick={() => {
          onAdd({ name: name.trim(), dose: dose.trim() });
          setName("");
          setDose("");
        }}
      >
        {t.studio.addMove}
      </Button>
    </div>
  );
}
