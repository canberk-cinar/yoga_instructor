import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { matchMove, type Move, MOVES, parseCommand } from "@forma/shared/poses";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Checkbox, Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { StickFigure } from "../../components/StickFigure/StickFigure";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Speed = "slow" | "normal" | "fast";
type Style = "line" | "color" | "outline";
type Line = { who: "ai" | "me"; text: string };

/** Design: WebTrainerAnim (+ the Shorts tab, W9b). */
export function Studio() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "shorts" ? "shorts" : "anim";
  return (
    <Page
      title={t.studio.studioTitle}
      heading={<Hero title={t.studio.studioTitle} lead={t.studio.studioLead} />}
    >
      <div style={{ alignSelf: "flex-start" }}>
        <Segmented
          label={t.studio.studioTitle}
          value={tab}
          onChange={(v) => setParams(v === "shorts" ? { tab: "shorts" } : {}, { replace: true })}
          options={[
            ["shorts", t.studio.tabShorts],
            ["anim", t.studio.tabAnim],
          ]}
        />
      </div>
      {tab === "shorts" ? (
        <Card as="section">
          <span>{t.studio.shortsSoon}</span>
        </Card>
      ) : (
        <AnimationStudio />
      )}
    </Page>
  );
}

function speak(text: string) {
  const synth = typeof window !== "undefined" ? window.speechSynthesis : undefined;
  if (!synth) return;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "tr-TR";
  synth.speak(u);
}

function AnimationStudio() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const [move, setMove] = useState<Move>(MOVES[0]!);
  const [speed, setSpeed] = useState<Speed>("normal");
  const [style, setStyle] = useState<Style>("line");
  const [mirror, setMirror] = useState(false);
  const [narration, setNarration] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [stepIdx, setStepIdx] = useState(0);
  const [lines, setLines] = useState<Line[]>([{ who: "ai", text: t.studio.animHello }]);
  const [draft, setDraft] = useState("");
  const [lessonId, setLessonId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const narrationRef = useRef(narration);
  useEffect(() => {
    narrationRef.current = narration;
  }, [narration]);
  const lessons = useQuery({
    queryKey: ["my-lessons"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/lessons")),
  });
  const saved = useQuery({
    queryKey: ["animations"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/animations")),
  });

  function send(text: string) {
    const msg = text.trim();
    if (!msg) return;
    const found = matchMove(msg);
    const cmd = parseCommand(msg);
    let reply: string;
    if (found) {
      setMove(found);
      reply = fill(t.studio.animReady, { name: found.name });
    } else if (Object.keys(cmd).length) {
      reply = t.studio.animChanged;
    } else {
      reply = fill(t.studio.animUnknown, { list: MOVES.map((m) => m.name).join(", ") });
    }
    if (cmd.speed) setSpeed(cmd.speed);
    if (cmd.style) setStyle(cmd.style);
    if (cmd.mirror !== undefined) setMirror((m) => !m);
    if (cmd.narration !== undefined) setNarration(cmd.narration);
    setLines((l) => [...l, { who: "me", text: msg }, { who: "ai", text: reply }]);
    setDraft("");
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/animations", {
          body: {
            move: move.key,
            title: move.name,
            speed,
            style,
            mirror,
            narration,
            lesson_id: lessonId || null,
          },
        }),
      );
      toast(t.studio.animSaved);
      await qc.invalidateQueries({ queryKey: ["animations"] });
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
        gap: 16,
        alignItems: "start",
      }}
    >
      <Card as="section" aria-label={t.studio.describe}>
        <ol
          aria-live="polite"
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 8,
            maxHeight: 360,
            overflow: "auto",
          }}
        >
          {lines.map((l, i) => (
            <li
              key={i}
              style={{
                alignSelf: l.who === "me" ? "flex-end" : "flex-start",
                maxWidth: "85%",
                padding: "10px 12px",
                borderRadius: 14,
                fontSize: 14,
                background: l.who === "me" ? "var(--color-text)" : "var(--color-subtle)",
                color: l.who === "me" ? "var(--color-card)" : "inherit",
              }}
            >
              {l.text}
            </li>
          ))}
        </ol>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {["Warrior II animasyonu yap", "Squat tekniğini göster", "Yavaşlat", "Renkli yap"].map((c) => (
            <Chip key={c} onClick={() => send(c)}>
              {c}
            </Chip>
          ))}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
          style={{ display: "flex", gap: 8 }}
        >
          <input
            aria-label={t.studio.describe}
            placeholder={t.studio.describe}
            value={draft}
            maxLength={200}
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
          <Button type="submit" disabled={!draft.trim()}>
            {t.studio.send}
          </Button>
        </form>
      </Card>
      <Card as="section" aria-labelledby="pv-h">
        <h2 id="pv-h" style={{ fontSize: 20 }}>
          {t.studio.preview} · {move.name}
        </h2>
        <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{move.category}</span>
        <div style={{ background: "var(--color-subtle)", borderRadius: 16, padding: 12, height: 320 }}>
          <StickFigure
            move={move}
            speed={speed}
            style={style}
            mirror={mirror}
            playing={playing}
            label={`${move.name} · ${move.steps[stepIdx] ?? ""}`}
            onStep={(i) => {
              setStepIdx(i);
              if (narrationRef.current) speak(move.steps[i] ?? "");
            }}
          />
        </div>
        <p aria-live="polite" style={{ margin: 0, fontSize: 14 }}>
          <strong style={{ fontWeight: 600 }}>
            {fill(t.studio.step, { n: stepIdx + 1, total: move.poses.length })}
          </strong>{" "}
          · {move.steps[stepIdx]}
        </p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <Button
            variant="secondary"
            size="small"
            aria-pressed={playing}
            onClick={() => setPlaying((p) => !p)}
          >
            {playing ? t.studio.pause : t.studio.play}
          </Button>
          <Segmented
            label={t.studio.speed}
            value={speed}
            onChange={setSpeed}
            options={[
              ["slow", t.studio.speed_slow],
              ["normal", t.studio.speed_normal],
              ["fast", t.studio.speed_fast],
            ]}
          />
          <Segmented
            label={t.studio.style}
            value={style}
            onChange={setStyle}
            options={[
              ["line", t.studio.style_line],
              ["color", t.studio.style_color],
              ["outline", t.studio.style_outline],
            ]}
          />
        </div>
        <Checkbox checked={mirror} onChange={setMirror}>
          {t.studio.mirror}
        </Checkbox>
        <Checkbox checked={narration} onChange={setNarration}>
          {t.studio.narration}
        </Checkbox>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <span style={{ fontSize: 13, fontWeight: 600 }}>{t.studio.pickLesson}</span>
          <select
            value={lessonId}
            onChange={(e) => setLessonId(e.target.value)}
            style={{ height: 40, borderRadius: 10, padding: "0 10px", font: "inherit" }}
          >
            <option value="">—</option>
            {(lessons.data ?? []).map((l) => (
              <option key={l.lesson_id} value={l.lesson_id}>
                {l.title}
              </option>
            ))}
          </select>
        </label>
        {error && <div role="alert">{error}</div>}
        <div>
          <Button loading={busy} onClick={() => void save()}>
            {t.studio.saveAnim}
          </Button>
        </div>
        <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.studio.safetyNote}</span>
      </Card>
      <Card as="section" aria-labelledby="sv-h">
        <h2 id="sv-h" style={{ fontSize: 20 }}>
          {t.studio.myAnims}
        </h2>
        {!saved.data?.length ? (
          <span style={{ color: "var(--color-text-secondary)" }}>{t.studio.noAnims}</span>
        ) : (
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
            {saved.data.map((a) => (
              <li key={a.animation_id}>
                <button
                  type="button"
                  onClick={() => {
                    const m = MOVES.find((x) => x.key === a.move);
                    if (m) {
                      setMove(m);
                      setSpeed(a.speed as Speed);
                      setStyle(a.style as Style);
                      setMirror(a.mirror);
                    }
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    color: "var(--color-brand-text)",
                    fontWeight: 600,
                  }}
                >
                  {a.title}
                </button>
                <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                  {" "}
                  · {t.studio[`speed_${a.speed as Speed}`]} · {t.studio[`style_${a.style as Style}`]}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
