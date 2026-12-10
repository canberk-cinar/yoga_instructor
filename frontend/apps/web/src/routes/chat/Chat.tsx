import { ApiError, type Schemas, unwrap } from "@forma/shared/api";
import { dativeTr, fill } from "@forma/shared/i18n";
import { coach as coachColors, type CoachSlug } from "@forma/shared/tokens";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Chip } from "../../components/Chip/Chip";
import { CoachMark } from "../../components/CoachMark/CoachMark";
import { Markdown } from "../../components/Markdown/Markdown";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import s from "./Chat.module.css";

type Reply = Schemas["ChatResponse"];
type Msg =
  | { role: "user"; text: string; redacted?: boolean }
  | { role: "assistant"; text: string; kind?: string; turnId?: string | null; removed?: number };

const REASONS = ["wrong", "unsafe", "unclear", "not_answered", "other"] as const;
const AREAS = [
  "neck",
  "shoulder",
  "wrist",
  "upper_back",
  "lower_back",
  "hip",
  "knee",
  "ankle",
  "other",
] as const;
const time = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }) : "";

/** The AI coach chat (design: MobileChat on the web, PlanChat's chat column). */
export function Chat() {
  const t = useT();
  const { me } = useAuth();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const urlThread = params.get("thread");
  // The conversation on screen, and the one whose stored history must be loaded. They differ when a
  // thread was started here: its messages are already on screen and must not be reloaded.
  const [threadId, setThreadId] = useState<string | null>(urlThread);
  const [toLoad, setToLoad] = useState<string | null>(urlThread);
  const [sent, setSent] = useState<Msg[]>([]); // this visit's turns, after the stored history
  const [seenUrl, setSeenUrl] = useState(urlThread);
  if (urlThread !== seenUrl) {
    // Adjusting state while rendering (not in an effect) when the URL changes: React's own pattern.
    setSeenUrl(urlThread);
    if (urlThread !== threadId) {
      setThreadId(urlThread); // the user opened another thread (sidebar link, back button, new chat)
      setToLoad(urlThread);
      setSent([]);
    }
  }
  const coaches = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const slug = (me?.profile.coach ?? "lina") as CoachSlug;
  const coach = coaches.data?.find((c) => c.slug === slug);
  const name = coach?.name ?? slug;

  const threads = useQuery({
    queryKey: ["threads", slug],
    queryFn: () => unwrap(api.GET("/api/v1/chat/threads", { params: { query: { coach: slug } } })),
  });
  const quota = useQuery({ queryKey: ["quota"], queryFn: () => unwrap(api.GET("/api/v1/me/quota")) });
  const history = useQuery({
    queryKey: ["thread", toLoad],
    enabled: !!toLoad,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/chat/threads/{thread_id}/messages", { params: { path: { thread_id: toLoad! } } }),
      ),
  });

  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ status: number; text: string } | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const stored: Msg[] =
    toLoad && history.data
      ? history.data.map((m) =>
          m.role === "user"
            ? { role: "user", text: m.content, redacted: m.redacted }
            : { role: "assistant", text: m.content },
        )
      : [];
  const messages = [...stored, ...sent];

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, busy]);

  const limitReached = quota.data ? quota.data.remaining <= 0 : false;
  const disabled = error?.status === 503;

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    setBusy(true);
    setError(null);
    setDraft("");
    setSent((m) => [...m, { role: "user", text: message }]);
    try {
      const r: Reply = await unwrap(
        api.POST("/api/v1/chat", {
          body: { message, coach: slug, ...(threadId ? { thread_id: threadId } : {}) },
        }),
      );
      if (r.thread_id !== threadId) {
        setThreadId(r.thread_id);
        setParams({ thread: r.thread_id }, { replace: true });
      }
      // The user's own line is shown as typed; the backend stored only the masked text.
      setSent((m) => [
        ...m,
        {
          role: "assistant",
          text: r.reply,
          kind: r.reply_kind,
          turnId: r.turn_id,
          removed: r.removed_claims.length,
        },
      ]);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["quota"] }),
        qc.invalidateQueries({ queryKey: ["threads", slug] }),
      ]);
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      const detail =
        err instanceof ApiError && typeof err.detail === "string" ? err.detail : t.states.errorBody;
      setError({ status, text: status === 409 ? t.chat.threadMismatch : detail });
      setSent((m) => m.slice(0, -1));
      setDraft(message);
      if (status === 429) await qc.invalidateQueries({ queryKey: ["quota"] });
    } finally {
      setBusy(false);
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(draft);
  };

  if (coaches.isPending) return <LoadingState />;

  return (
    <Page
      title={fill(t.chat.title, { name })}
      heading={
        <header className={s.header}>
          <CoachMark who={slug} size={48} />
          <div className={s.headerText}>
            <h1 style={{ fontSize: 22, letterSpacing: "-0.02em" }}>{fill(t.chat.title, { name })}</h1>
            <span className={s.meta}>{fill(t.chat.subtitle, { focus: coach?.focus.tr ?? "" })}</span>
          </div>
          <Button variant="secondary" size="small" onClick={() => setParams({}, { replace: true })}>
            {t.chat.newChat}
          </Button>
          <ButtonLink to="/coaches" variant="secondary" size="small">
            {t.chat.change}
          </ButtonLink>
        </header>
      }
    >
      <div className={s.layout}>
        <nav aria-label={t.chat.history} className={s.threads}>
          <strong style={{ fontSize: 14, padding: "4px 8px" }}>{t.chat.history}</strong>
          {threads.data?.length ? (
            threads.data.map((th) => (
              <Link
                key={th.thread_id}
                to={`/chat?thread=${th.thread_id}`}
                className={s.threadLink}
                aria-current={th.thread_id === threadId ? "true" : undefined}
              >
                {new Date(th.last_seen_at).toLocaleString("tr-TR", {
                  day: "numeric",
                  month: "short",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </Link>
            ))
          ) : (
            <span className={s.meta} style={{ padding: "4px 8px" }}>
              {t.chat.noHistory}
            </span>
          )}
        </nav>

        <section className={s.panel} aria-label={fill(t.chat.title, { name })}>
          {coach && !coach.ready && (
            <div
              role="note"
              style={{
                margin: 16,
                marginBottom: 0,
                padding: "12px 14px",
                borderRadius: 12,
                background: "var(--color-warning-bg)",
                color: "var(--color-warning-text)",
                fontSize: 14,
              }}
            >
              {fill(t.chat.notReady, { name })}
            </div>
          )}
          <div className={s.messages} aria-live="polite">
            {toLoad && history.isPending && <LoadingState />}
            {history.isError && <ErrorState onRetry={() => void history.refetch()} />}
            {messages.map((m, i) =>
              m.role === "user" ? (
                m.redacted ? (
                  <div key={i} className={s.redacted}>
                    {t.chat.redacted}
                  </div>
                ) : (
                  <div key={i} className={s.user}>
                    <span className="visually-hidden">{t.chat.you}: </span>
                    {m.text}
                  </div>
                )
              ) : (
                <AssistantMessage key={i} msg={m} coach={slug} name={name} />
              ),
            )}
            {!messages.length && !busy && !threadId && (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div
                  className={`${s.bubble}`}
                  style={{ alignSelf: "flex-start", background: `var(--coach-${slug}-bg)` }}
                >
                  {coach?.description.tr}
                </div>
                <div className={s.actions}>
                  {(t.suggestions[slug] ?? "").split("|").map((q) => (
                    <Chip key={q} onClick={() => void send(q)} disabled={limitReached || disabled}>
                      {q}
                    </Chip>
                  ))}
                </div>
              </div>
            )}
            {busy && (
              <span className={s.typing} role="status">
                {fill(t.chat.sending, { name })}
              </span>
            )}
            <div ref={end} />
          </div>

          <form className={s.compose} onSubmit={onSubmit}>
            {disabled ? (
              <EmptyState title={t.chat.disabledTitle} body={t.chat.disabledBody} />
            ) : limitReached ? (
              <EmptyState
                title={t.chat.limitTitle}
                body={fill(t.chat.limitBody, { time: time(quota.data?.resets_at) })}
                action={<ButtonLink to="/premium">{t.chat.limitCta}</ButtonLink>}
              />
            ) : null}
            {error && !disabled && (
              <div
                role="alert"
                style={{
                  padding: "10px 12px",
                  borderRadius: 12,
                  background: "var(--color-warning-bg)",
                  color: "var(--color-warning-text)",
                  fontSize: 14,
                }}
              >
                {error.text}
              </div>
            )}
            {quota.data && (
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div className={s.meter} aria-hidden="true">
                  <span
                    style={{
                      width: `${Math.min(100, (quota.data.used / Math.max(1, quota.data.limit)) * 100)}%`,
                    }}
                  />
                </div>
                <span className={s.meta}>
                  {fill(t.chat.quota, { used: quota.data.used, limit: quota.data.limit })}
                  {quota.data.resets_at
                    ? ` · ${fill(t.chat.quotaReset, { time: time(quota.data.resets_at) })}`
                    : ""}
                </span>
              </div>
            )}
            <span className={s.meta}>{fill(t.chat.disclaimer, { name })}</span>
            <div className={s.inputRow}>
              <input
                className={s.input}
                aria-label={fill(t.chat.inputLabel, { to: dativeTr(name) })}
                placeholder={fill(t.chat.placeholder, { to: dativeTr(name) })}
                value={draft}
                maxLength={2000}
                onChange={(e) => setDraft(e.target.value)}
                disabled={busy || limitReached || disabled}
              />
              <button
                type="submit"
                className={s.send}
                aria-label={t.chat.send}
                disabled={!draft.trim() || busy || limitReached || disabled}
              >
                <svg
                  aria-hidden="true"
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M4 12 20 4l-6 16-3-7z" />
                </svg>
              </button>
            </div>
          </form>
        </section>
      </div>
    </Page>
  );
}

function AssistantMessage({
  msg,
  coach,
  name,
}: {
  msg: Extract<Msg, { role: "assistant" }>;
  coach: CoachSlug;
  name: string;
}) {
  const t = useT();
  const tone =
    msg.kind === "emergency"
      ? s.emergency
      : msg.kind === "referral" || msg.kind === "general_mode"
        ? s.info
        : msg.kind === "abstain" || msg.kind === "fallback"
          ? s.muted
          : "";
  return (
    <div className={s.ai}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <CoachMark who={coach} size={24} />
        <span
          className={s.meta}
          style={{ color: coachColors[coach] ? `var(--coach-${coach}-text)` : undefined, fontWeight: 600 }}
        >
          {name}
        </span>
      </div>
      <div className={`${s.bubble} ${tone}`} role={msg.kind === "emergency" ? "alert" : undefined}>
        <Markdown text={msg.text} />
      </div>
      {!!msg.removed && <span className={s.meta}>{fill(t.chat.removed, { n: msg.removed })}</span>}
      {msg.turnId && msg.kind !== "emergency" && <Feedback turnId={msg.turnId} />}
    </div>
  );
}

function Feedback({ turnId }: { turnId: string }) {
  const t = useT();
  const [vote, setVote] = useState<"up" | "down" | null>(null);
  const [reason, setReason] = useState<string | null>(null);
  const [reporting, setReporting] = useState(false);
  const [area, setArea] = useState<(typeof AREAS)[number] | null>(null);
  const [severity, setSeverity] = useState<"mild" | "severe" | null>(null);
  const [advice, setAdvice] = useState<string | null>(null);
  const [error, setError] = useState(false);

  async function post(body: Schemas["FeedbackIn"]) {
    setError(false);
    try {
      return await unwrap(api.POST("/api/v1/feedback", { body }));
    } catch {
      setError(true);
      return null;
    }
  }

  const rate = async (kind: "up" | "down", why: string | null = null) => {
    setVote(kind);
    setReason(why);
    await post({
      turn_id: turnId,
      kind,
      reason: why as Schemas["FeedbackIn"]["reason"],
      body_area: null,
      severity: null,
      language: "tr",
    });
  };
  const report = async () => {
    if (!area || !severity) return;
    const out = await post({
      turn_id: turnId,
      kind: "discomfort",
      reason: null,
      body_area: area,
      severity,
      language: "tr",
    });
    if (out) setAdvice(out.advice ?? t.chat.thanks);
  };

  const reasons = t.chat.reasons.split("|");
  const areas = t.chat.areas.split("|");
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div className={s.actions}>
        <button
          type="button"
          className={s.iconBtn}
          aria-pressed={vote === "up"}
          aria-label={t.chat.helpful}
          onClick={() => void rate("up")}
        >
          <svg
            aria-hidden="true"
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M7 11v9H4v-9zM7 11l4-7a2 2 0 0 1 3 2l-1 4h5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 16.8 20H7" />
          </svg>
        </button>
        <button
          type="button"
          className={s.iconBtn}
          aria-pressed={vote === "down"}
          aria-label={t.chat.notHelpful}
          onClick={() => void rate("down")}
        >
          <svg
            aria-hidden="true"
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M17 13V4h3v9zM17 13l-4 7a2 2 0 0 1-3-2l1-4H6a2 2 0 0 1-2-2.3l1.2-6A2 2 0 0 1 7.2 4H17" />
          </svg>
        </button>
        <button
          type="button"
          className={s.iconBtn}
          aria-expanded={reporting}
          onClick={() => setReporting(!reporting)}
        >
          {t.chat.report}
        </button>
        {vote && <span className={s.meta}>{t.chat.thanks}</span>}
      </div>
      {vote === "down" && (
        <div className={s.actions} role="group" aria-label={t.chat.why}>
          {REASONS.map((k, i) => (
            <Chip key={k} selected={reason === k} onClick={() => void rate("down", k)}>
              {reasons[i]}
            </Chip>
          ))}
        </div>
      )}
      {reporting && !advice && (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 8,
            padding: 12,
            borderRadius: 14,
            background: "var(--color-subtle)",
          }}
        >
          <span style={{ fontSize: 14, fontWeight: 600 }}>{t.chat.reportTitle}</span>
          <div className={s.actions}>
            {AREAS.map((k, i) => (
              <Chip key={k} selected={area === k} onClick={() => setArea(k)}>
                {areas[i]}
              </Chip>
            ))}
          </div>
          <span style={{ fontSize: 14, fontWeight: 600 }}>{t.chat.severity}</span>
          <div className={s.actions}>
            <Chip selected={severity === "mild"} onClick={() => setSeverity("mild")}>
              {t.chat.mild}
            </Chip>
            <Chip selected={severity === "severe"} onClick={() => setSeverity("severe")}>
              {t.chat.severe}
            </Chip>
          </div>
          <Button
            size="small"
            disabled={!area || !severity}
            onClick={() => void report()}
            style={{ alignSelf: "flex-start" }}
          >
            {t.chat.submitReport}
          </Button>
        </div>
      )}
      {advice && (
        <div
          role="status"
          style={{
            padding: "10px 12px",
            borderRadius: 12,
            background: "var(--color-warning-bg)",
            color: "var(--color-warning-text)",
            fontSize: 14,
          }}
        >
          {advice}
        </div>
      )}
      {error && (
        <span role="alert" className={s.meta}>
          {t.states.errorBody}
        </span>
      )}
    </div>
  );
}
