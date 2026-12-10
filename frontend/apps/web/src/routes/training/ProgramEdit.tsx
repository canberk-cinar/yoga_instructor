import { type Schemas, unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Chip } from "../../components/Chip/Chip";
import { CoachMark } from "../../components/CoachMark/CoachMark";
import { Hero } from "../../components/Hero/Hero";
import { LockedFeature, useFeature } from "../../components/Locked/LockedFeature";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";
import { useProgram } from "../../lib/training";
import { errorText } from "../auth/AuthLayout";
import chat from "../chat/Chat.module.css";
import { coachName } from "../Today";
import s from "./Training.module.css";

type Alt = Schemas["AlternativeOut"];
type Msg =
  | { who: "user"; text: string }
  | { who: "coach"; text: string; options?: { sessionId: string; index: number; old: string; alts: Alt[] } };

/** Design: WebProgramChat. No LLM: the "coach" offers the generator's suitable alternatives. */
export function ProgramEdit() {
  const t = useT();
  const qc = useQueryClient();
  const program = useProgram();
  const today = new Date().toISOString().slice(0, 10);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [busy, setBusy] = useState(false);
  const allowed = useFeature("program_chat");

  if (!allowed)
    return (
      <Page title={t.premium.lockedProgramChatTitle} heading={null}>
        <LockedFeature
          title={t.premium.lockedProgramChatTitle}
          body={t.premium.lockedProgramChatBody}
          perks={t.premium.lockedProgramChatPerks.split("|")}
          back="/program"
        />
      </Page>
    );
  if (program.isPending)
    return (
      <Page title={t.training.editTitle}>
        <LoadingState />
      </Page>
    );
  if (program.isError)
    return (
      <Page title={t.training.editTitle}>
        <ErrorState onRetry={() => void program.refetch()} />
      </Page>
    );
  const p = program.data;
  if (!p)
    return (
      <Page title={t.training.editTitle}>
        <EmptyState title={t.training.noProgramTitle} body={t.training.noProgramBody} />
      </Page>
    );

  const coach = p.coach as CoachSlug;
  const upcoming = p.sessions.filter((x) => x.scheduled_on >= today && !x.done);
  const session = upcoming.find((x) => x.session_id === sessionId) ?? upcoming[0];
  const day = (iso: string) =>
    new Date(iso).toLocaleDateString("tr-TR", { weekday: "short", day: "numeric", month: "short" });

  async function ask(index: number, name: string) {
    if (!session) return;
    setBusy(true);
    setMessages((m) => [...m, { who: "user", text: fill(t.training.whatInstead, { name }) }]);
    try {
      const alts = await unwrap(
        api.GET("/api/v1/program/sessions/{session_id}/alternatives", {
          params: { path: { session_id: session.session_id }, query: { index } },
        }),
      );
      setMessages((m) => [
        ...m,
        alts.length
          ? {
              who: "coach",
              text: fill(t.training.alternativesFor, { name }),
              options: { sessionId: session.session_id, index, old: name, alts },
            }
          : { who: "coach", text: t.training.noAlternatives },
      ]);
    } catch (err) {
      setMessages((m) => [...m, { who: "coach", text: errorText(err, t.states.errorBody) }]);
    } finally {
      setBusy(false);
    }
  }

  async function swap(o: NonNullable<Extract<Msg, { who: "coach" }>["options"]>, alt: Alt) {
    setBusy(true);
    try {
      await unwrap(
        api.POST("/api/v1/program/sessions/{session_id}/swap", {
          params: { path: { session_id: o.sessionId } },
          body: { index: o.index, exercise: alt.exercise },
        }),
      );
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["program"] }),
        qc.invalidateQueries({ queryKey: ["today"] }),
      ]);
      setMessages((m) => [
        ...m,
        { who: "coach", text: fill(t.training.swapped, { old: o.old, new: alt.name }) },
      ]);
    } catch (err) {
      setMessages((m) => [...m, { who: "coach", text: errorText(err, t.states.errorBody) }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page
      title={t.training.editTitle}
      heading={<Hero title={t.training.editTitle} lead={t.training.editLead} />}
    >
      <section className={chat.panel} aria-label={t.training.editTitle}>
        <div className={chat.messages} aria-live="polite">
          <div className={chat.ai}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <CoachMark who={coach} size={24} />
              <span className={chat.meta} style={{ fontWeight: 600 }}>
                {coachName(coach)}
              </span>
            </div>
            <div className={chat.bubble}>{t.training.editIntro}</div>
          </div>
          {messages.map((m, i) =>
            m.who === "user" ? (
              <div key={i} className={chat.user}>
                {m.text}
              </div>
            ) : (
              <div key={i} className={chat.ai}>
                <div className={chat.bubble}>{m.text}</div>
                {m.options && (
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))",
                      gap: 8,
                    }}
                  >
                    {m.options.alts.map((a) => (
                      <div
                        key={a.exercise}
                        style={{
                          border: "1px solid var(--color-line)",
                          borderRadius: 14,
                          padding: 12,
                          display: "flex",
                          flexDirection: "column",
                          gap: 6,
                          background: "var(--color-card)",
                        }}
                      >
                        <strong>{a.name}</strong>
                        <span className={s.meta}>{a.cues[0]}</span>
                        <Button
                          size="small"
                          variant="secondary"
                          disabled={busy}
                          onClick={() => void swap(m.options!, a)}
                        >
                          {t.training.useThis}
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ),
          )}
        </div>
        <div className={chat.compose}>
          <div
            role="group"
            aria-label={t.training.pickSession}
            style={{ display: "flex", gap: 6, flexWrap: "wrap" }}
          >
            {upcoming.slice(0, 8).map((x) => (
              <Chip
                key={x.session_id}
                selected={x.session_id === session?.session_id}
                onClick={() => setSessionId(x.session_id)}
              >
                {day(x.scheduled_on)} · {x.title}
              </Chip>
            ))}
          </div>
          {session && (
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {session.items.map((it) => (
                <Chip
                  key={`${session.session_id}-${it.index}`}
                  disabled={busy}
                  onClick={() => void ask(it.index, it.name)}
                >
                  {fill(t.training.whatInstead, { name: it.name })}
                </Chip>
              ))}
            </div>
          )}
          <span className={chat.meta}>{t.training.painWarning}</span>
        </div>
      </section>
    </Page>
  );
}
