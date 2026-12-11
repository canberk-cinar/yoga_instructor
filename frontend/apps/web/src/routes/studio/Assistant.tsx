import { unwrap } from "@forma/shared/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";
import type { Lesson } from "./Library";

type Turn = {
  who: "me" | "ai";
  text: string;
  coverage?: Record<string, number>;
  suggestions?: { area: string; name: string; dose: string }[];
  plan?: Lesson | null;
  chips?: string[];
};

/** Design: WebTrainerAI (PlanChat, trainer). Rule-based until an AI key is connected. */
export function Assistant() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [target, setTarget] = useState("");
  const [error, setError] = useState<string | null>(null);
  const lessons = useQuery({
    queryKey: ["my-lessons"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/lessons")),
  });
  const ask = useMutation({
    mutationFn: (message: string) => unwrap(api.POST("/api/v1/trainer/assistant", { body: { message } })),
    onSuccess: (r) =>
      setTurns((ts) => [
        ...ts,
        {
          who: "ai",
          text: r.text,
          coverage: r.intent === "analyze" ? r.coverage : undefined,
          suggestions: r.suggestions as Turn["suggestions"],
          plan: r.plan as unknown as Lesson | null,
          chips: r.chips,
        },
      ]),
    onError: (err) => setError(errorText(err, t.states.errorBody)),
  });
  function send(text: string) {
    const msg = text.trim();
    if (!msg) return;
    setError(null);
    setTurns((ts) => [...ts, { who: "me", text: msg }]);
    setDraft("");
    ask.mutate(msg);
  }
  async function addMove(m: { name: string; dose: string }) {
    const lesson = (lessons.data ?? []).find((l) => l.lesson_id === target) as Lesson | undefined;
    if (!lesson) return;
    const blocks = lesson.blocks.map((b, i) =>
      i === Math.min(1, lesson.blocks.length - 1) ? { ...b, moves: [...b.moves, m] } : b,
    );
    try {
      await unwrap(
        api.PATCH("/api/v1/trainer/lessons/{lesson_id}", {
          params: { path: { lesson_id: lesson.lesson_id } },
          body: { blocks },
        }),
      );
      toast(t.studio.added);
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  async function savePlan(p: Lesson) {
    try {
      const saved = await unwrap(
        api.POST("/api/v1/trainer/lessons", {
          body: {
            title: p.title,
            branch: p.branch,
            variant: p.variant,
            level: p.level as "all",
            minutes: p.minutes,
            place: p.place as "both",
            blurb: p.blurb,
            blocks: p.blocks,
          },
        }),
      );
      toast(t.studio.saved);
      await qc.invalidateQueries({ queryKey: ["my-lessons"] });
      void navigate(`/trainer/library/${saved.lesson_id}`);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  const start = ["Derslerimi analiz et", "Bana ne ekleyebilirim?", "Yeni ders planı yaz"];
  const lastChips = turns.length ? (turns[turns.length - 1]!.chips ?? []) : start;
  return (
    <Page
      title={t.studio.assistTitle}
      heading={<Hero title={t.studio.assistTitle} lead={t.studio.assistLead} />}
    >
      <Card as="section" aria-label={t.studio.assistTitle}>
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.studio.assistNote}</span>
        <ol
          aria-live="polite"
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          {turns.map((x, i) => (
            <li
              key={i}
              style={{
                alignSelf: x.who === "me" ? "flex-end" : "stretch",
                maxWidth: x.who === "me" ? "75%" : "100%",
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <span
                style={{
                  padding: "10px 12px",
                  borderRadius: 14,
                  fontSize: 15,
                  background: x.who === "me" ? "var(--color-text)" : "var(--color-subtle)",
                  color: x.who === "me" ? "var(--color-card)" : "inherit",
                  alignSelf: x.who === "me" ? "flex-end" : "flex-start",
                }}
              >
                {x.text}
              </span>
              {x.coverage && (
                <figure style={{ margin: 0 }} aria-label={t.studio.coverage}>
                  <figcaption style={{ fontSize: 13, fontWeight: 600, marginBottom: 6 }}>
                    {t.studio.coverage}
                  </figcaption>
                  <ul
                    style={{
                      margin: 0,
                      padding: 0,
                      listStyle: "none",
                      display: "flex",
                      flexDirection: "column",
                      gap: 6,
                    }}
                  >
                    {Object.entries(x.coverage).map(([area, pct]) => (
                      <li
                        key={area}
                        style={{
                          display: "grid",
                          gridTemplateColumns: "150px 1fr 44px",
                          gap: 8,
                          alignItems: "center",
                          fontSize: 13,
                        }}
                      >
                        <span>{area}</span>
                        <span
                          aria-hidden="true"
                          style={{ height: 8, borderRadius: 999, background: "var(--color-line)" }}
                        >
                          <span
                            style={{
                              display: "block",
                              height: "100%",
                              width: `${pct}%`,
                              borderRadius: 4,
                              background: pct < 34 ? "var(--cat-strength-accent)" : "var(--color-brand)",
                            }}
                          />
                        </span>
                        <strong style={{ fontWeight: 600, textAlign: "right" }}>%{pct}</strong>
                      </li>
                    ))}
                  </ul>
                </figure>
              )}
              {!!x.suggestions?.length && (
                <ul
                  style={{
                    margin: 0,
                    padding: 0,
                    listStyle: "none",
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  {x.suggestions.map((m, j) => (
                    <li
                      key={j}
                      style={{
                        display: "flex",
                        gap: 8,
                        alignItems: "center",
                        flexWrap: "wrap",
                        padding: "8px 10px",
                        border: "1px solid var(--color-line)",
                        borderRadius: 12,
                      }}
                    >
                      <span style={{ flex: 1 }}>
                        <strong style={{ fontWeight: 600 }}>{m.name}</strong> · {m.dose}{" "}
                        <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>({m.area})</span>
                      </span>
                      <Button
                        size="small"
                        variant="secondary"
                        disabled={!target}
                        onClick={() => void addMove({ name: m.name, dose: m.dose })}
                      >
                        {t.studio.addToLesson}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
              {x.plan && (
                <div
                  style={{
                    border: "1px solid var(--color-line)",
                    borderRadius: 14,
                    padding: 12,
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <strong style={{ fontWeight: 600 }}>
                    {x.plan.title} · {x.plan.minutes} dk
                  </strong>
                  {x.plan.blocks.map((b, j) => (
                    <span key={j} style={{ fontSize: 14 }}>
                      {b.name} ({b.minutes} dk): {b.moves.map((m) => m.name).join(", ")}
                    </span>
                  ))}
                  <div>
                    <Button size="small" onClick={() => void savePlan(x.plan!)}>
                      {t.studio.saveAsLesson}
                    </Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ol>
        {turns.some((x) => x.suggestions?.length) && (
          <label style={{ display: "flex", flexDirection: "column", gap: 4, maxWidth: 360 }}>
            <span style={{ fontSize: 13, fontWeight: 600 }}>{t.studio.pickLesson}</span>
            <select
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              style={{ height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" }}
            >
              <option value="">{(lessons.data ?? []).length ? "—" : t.studio.noLesson}</option>
              {(lessons.data ?? []).map((l) => (
                <option key={l.lesson_id} value={l.lesson_id}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>
        )}
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {lastChips.map((c) => (
            <Chip key={c} onClick={() => send(c)}>
              {c}
            </Chip>
          ))}
        </div>
        {error && <div role="alert">{error}</div>}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
          style={{ display: "flex", gap: 8 }}
        >
          <input
            aria-label={t.studio.ask}
            placeholder={t.studio.ask}
            value={draft}
            maxLength={500}
            onChange={(e) => setDraft(e.target.value)}
            style={{
              flex: 1,
              minWidth: 0,
              height: 44,
              padding: "0 14px",
              borderRadius: 12,
              border: "1px solid var(--color-line-input)",
              background: "var(--color-card)",
              color: "inherit",
              font: "inherit",
            }}
          />
          <Button type="submit" loading={ask.isPending} disabled={!draft.trim()}>
            {t.studio.send}
          </Button>
        </form>
      </Card>
    </Page>
  );
}
