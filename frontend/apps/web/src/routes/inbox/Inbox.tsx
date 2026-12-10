import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import type { CategoryName, CoachSlug } from "@forma/shared/tokens";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Segmented } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

type Kind = "advice" | "booking" | "wait" | "remind" | "coach" | "pay" | "group" | "consent" | "system";
type Filter = "all" | "unread" | "booking" | "advice" | "coach";

/** Notification type → the category colours the design gives it (system stays neutral). */
const TONE: Record<Kind, CategoryName | undefined> = {
  advice: "strength",
  booking: "cardio",
  wait: "live",
  remind: "yoga",
  coach: "health",
  pay: "nutrition",
  group: "live",
  consent: "dance",
  system: undefined,
};

function useWhen() {
  const t = useT();
  return (iso: string) => {
    const d = new Date(iso);
    const min = Math.round((Date.now() - d.getTime()) / 60_000);
    if (min < 1) return t.inbox.justNow;
    if (min < 60) return fill(t.inbox.minutesAgo, { n: min });
    if (min < 24 * 60 && d.getDate() === new Date().getDate())
      return fill(t.inbox.hoursAgo, { n: Math.round(min / 60) });
    if (min < 48 * 60) return t.inbox.yesterday;
    return d.toLocaleDateString("tr-TR", { day: "numeric", month: "long" });
  };
}

/** Design: WebNotifications / WebMessages (InboxCenter). */
export function Inbox() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "messages" ? "messages" : "notifications";
  return (
    <Page
      title={tab === "messages" ? t.inbox.tabMsgs : t.inbox.title}
      heading={<Hero title={t.inbox.title} lead={t.inbox.lead} />}
    >
      <div style={{ alignSelf: "flex-start" }}>
        <Segmented
          label={t.inbox.title}
          value={tab}
          onChange={(v) => setParams(v === "messages" ? { tab: "messages" } : {}, { replace: true })}
          options={[
            ["notifications", t.inbox.tabNotifs],
            ["messages", t.inbox.tabMsgs],
          ]}
        />
      </div>
      {tab === "notifications" ? <Notifications /> : <Messages />}
    </Page>
  );
}

function Notifications() {
  const t = useT();
  const when = useWhen();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<Filter>("all");
  const list = useQuery({
    queryKey: ["notifications"],
    queryFn: () => unwrap(api.GET("/api/v1/notifications")),
  });
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["notifications"] }),
      qc.invalidateQueries({ queryKey: ["unread"] }),
    ]);
  const readOne = useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST("/api/v1/notifications/{notification_id}/read", {
          params: { path: { notification_id: id } },
        }),
      ),
    onSuccess: refresh,
  });
  const readAll = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/notifications/read-all")),
    onSuccess: refresh,
  });

  if (list.isPending) return <LoadingState />;
  if (list.isError) return <ErrorState onRetry={() => void list.refetch()} />;
  const items = list.data;
  const unread = items.filter((n) => !n.read_at).length;
  const shown = items.filter((n) =>
    filter === "all" ? true : filter === "unread" ? !n.read_at : n.type === filter,
  );
  const filters: [Filter, string][] = [
    ["all", t.inbox.filterAll],
    ["unread", fill(t.inbox.filterUnread, { n: unread })],
    ["booking", t.inbox.filterBooking],
    ["advice", t.inbox.filterAdvice],
    ["coach", t.inbox.filterCoach],
  ];

  async function open(id: string, link: string | null, isUnread: boolean) {
    if (isUnread) await readOne.mutateAsync(id);
    if (link) void navigate(link);
  }

  return (
    <Card as="section" aria-label={t.inbox.tabNotifs}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        {filters.map(([key, label]) => (
          <Chip key={key} selected={filter === key} onClick={() => setFilter(key)}>
            {label}
          </Chip>
        ))}
        <span style={{ flex: 1 }} />
        <Button
          variant="ghost"
          disabled={unread === 0}
          loading={readAll.isPending}
          onClick={() => readAll.mutate()}
        >
          {t.inbox.markAll}
        </Button>
      </div>
      {shown.length === 0 ? (
        <p
          style={{ margin: 0, padding: "28px 0", textAlign: "center", color: "var(--color-text-secondary)" }}
        >
          {t.inbox.empty}
        </p>
      ) : (
        <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column" }}>
          {shown.map((n) => {
            const isUnread = !n.read_at;
            const kind = n.type as Kind;
            return (
              <li
                key={n.notification_id}
                style={{
                  display: "flex",
                  gap: 14,
                  padding: "16px 4px",
                  borderTop: "1px solid var(--color-line)",
                }}
              >
                <span
                  aria-hidden="true"
                  style={{
                    width: 40,
                    height: 40,
                    flexShrink: 0,
                    borderRadius: 12,
                    display: "grid",
                    placeItems: "center",
                    fontSize: 12,
                    fontWeight: 600,
                    background: TONE[kind] ? `var(--cat-${TONE[kind]}-bg)` : "var(--color-disabled)",
                    color: TONE[kind] ? `var(--cat-${TONE[kind]}-text)` : "var(--color-text-body)",
                  }}
                >
                  {t.inbox[`tag_${kind}`]}
                </span>
                <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
                  <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    {isUnread && (
                      <span
                        aria-hidden="true"
                        style={{
                          width: 8,
                          height: 8,
                          borderRadius: 999,
                          background: "var(--color-brand)",
                          flexShrink: 0,
                        }}
                      />
                    )}
                    <strong style={{ fontWeight: 600, fontSize: 15 }}>{n.title}</strong>
                    {isUnread && <span className="visually-hidden">({t.inbox.unreadLabel})</span>}
                  </span>
                  <span style={{ fontSize: 14, color: "var(--color-text-body)" }}>{n.body}</span>
                  <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
                    {when(n.created_at)}
                  </span>
                  {n.action && n.link && (
                    <span>
                      <Button
                        variant="secondary"
                        onClick={() => void open(n.notification_id, n.link, isUnread)}
                      >
                        {n.action}
                      </Button>
                    </span>
                  )}
                  {!n.action && isUnread && (
                    <span>
                      <Button variant="ghost" onClick={() => readOne.mutate(n.notification_id)}>
                        {t.inbox.markRead}
                      </Button>
                    </span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function Messages() {
  const [params] = useSearchParams();
  const open = params.get("c");
  return open ? <Thread id={open} /> : <Conversations />;
}

function Conversations() {
  const t = useT();
  const when = useWhen();
  const { me } = useAuth();
  const slug = (me?.profile.coach ?? "lina") as CoachSlug;
  const coaches = useQuery({ queryKey: ["coaches"], queryFn: () => unwrap(api.GET("/api/v1/coaches")) });
  const people = useQuery({
    queryKey: ["conversations"],
    queryFn: () => unwrap(api.GET("/api/v1/conversations")),
  });
  const threads = useQuery({
    queryKey: ["threads", slug],
    queryFn: () => unwrap(api.GET("/api/v1/chat/threads", { params: { query: { coach: slug } } })),
  });
  if (threads.isPending || people.isPending) return <LoadingState />;
  if (threads.isError || people.isError)
    return <ErrorState onRetry={() => void Promise.all([threads.refetch(), people.refetch()])} />;
  const name = coaches.data?.find((c) => c.slug === slug)?.name ?? slug;
  const row = {
    display: "flex",
    gap: 12,
    alignItems: "center",
    padding: "14px 4px",
    color: "inherit",
    textDecoration: "none",
  } as const;
  const avatar = (bg: string, fg: string, letter: string) => (
    <span
      aria-hidden="true"
      style={{
        width: 40,
        height: 40,
        borderRadius: 999,
        display: "grid",
        placeItems: "center",
        fontWeight: 600,
        background: bg,
        color: fg,
        flexShrink: 0,
      }}
    >
      {letter}
    </span>
  );
  const empty = threads.data.length === 0 && people.data.length === 0;
  return (
    <Card as="section" aria-label={t.inbox.tabMsgs}>
      {empty ? (
        <EmptyState
          title={t.inbox.msgsEmptyTitle}
          body={t.inbox.msgsEmptyBody}
          action={<ButtonLink to="/chat">{t.inbox.newChat}</ButtonLink>}
        />
      ) : (
        <ul style={{ margin: 0, padding: 0, listStyle: "none" }}>
          {people.data.map((c) => (
            <li key={c.conversation_id} style={{ borderTop: "1px solid var(--color-line)" }}>
              <Link to={`?tab=messages&c=${c.conversation_id}`} style={row}>
                {avatar(
                  "var(--color-brand-light)",
                  "var(--color-brand-on-light)",
                  c.other_name.trim()[0]?.toLocaleUpperCase("tr") ?? "?",
                )}
                <span style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
                  <strong style={{ fontWeight: 600 }}>
                    {c.other_name}
                    {c.unread && <span className="visually-hidden"> ({t.inbox.unreadLabel})</span>}
                  </strong>
                  <span
                    style={{
                      fontSize: 13,
                      color: "var(--color-text-secondary)",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {c.last_body ?? (c.role === "member" ? t.trainer.trainerSub : t.trainer.studentSub)}
                  </span>
                </span>
                {c.last_message_at && (
                  <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
                    {when(c.last_message_at)}
                  </span>
                )}
                {c.unread && (
                  <span
                    aria-hidden="true"
                    style={{ width: 9, height: 9, borderRadius: 999, background: "var(--color-brand)" }}
                  />
                )}
              </Link>
            </li>
          ))}
          {threads.data.map((th) => (
            <li key={th.thread_id} style={{ borderTop: "1px solid var(--color-line)" }}>
              <Link to={`/chat?thread=${encodeURIComponent(th.thread_id)}`} style={row}>
                {avatar(`var(--coach-${slug}-bg)`, `var(--coach-${slug}-text)`, name[0] ?? "?")}
                <span style={{ flex: 1, display: "flex", flexDirection: "column" }}>
                  <strong style={{ fontWeight: 600 }}>{name}</strong>
                  <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                    {t.inbox.coachSub}
                  </span>
                </span>
                <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>
                  {when(th.last_seen_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Thread({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const people = useQuery({
    queryKey: ["conversations"],
    queryFn: () => unwrap(api.GET("/api/v1/conversations")),
  });
  const msgs = useQuery({
    queryKey: ["messages", id],
    refetchInterval: 15_000,
    queryFn: async () => {
      const rows = await unwrap(
        api.GET("/api/v1/conversations/{conversation_id}/messages", {
          params: { path: { conversation_id: id } },
        }),
      );
      await api.POST("/api/v1/conversations/{conversation_id}/read", {
        params: { path: { conversation_id: id } },
      });
      void qc.invalidateQueries({ queryKey: ["unread"] });
      return rows;
    },
  });
  const send = useMutation({
    mutationFn: (body: string) =>
      unwrap(
        api.POST("/api/v1/conversations/{conversation_id}/messages", {
          params: { path: { conversation_id: id } },
          body: { body },
        }),
      ),
    onSuccess: async () => {
      setDraft("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["messages", id] }),
        qc.invalidateQueries({ queryKey: ["conversations"] }),
      ]);
    },
    onError: (err) => setError(errorText(err, t.states.errorBody)),
  });
  const conv = people.data?.find((c) => c.conversation_id === id);
  const time = (iso: string) =>
    new Date(iso).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  return (
    <Card as="section" aria-labelledby="thread-h">
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <Link to="?tab=messages" style={{ color: "var(--color-brand-text)", fontWeight: 600 }}>
          ‹ {t.trainer.backToList}
        </Link>
      </div>
      <h2 id="thread-h" style={{ fontSize: 20 }}>
        {conv?.other_name ?? ""}
        {conv && (
          <span style={{ fontSize: 13, fontWeight: 500, color: "var(--color-text-secondary)" }}>
            {" · "}
            {conv.role === "member" ? t.trainer.trainerSub : t.trainer.studentSub}
          </span>
        )}
      </h2>
      {msgs.isPending ? (
        <LoadingState />
      ) : msgs.isError ? (
        <ErrorState onRetry={() => void msgs.refetch()} />
      ) : msgs.data.length === 0 ? (
        <p style={{ margin: 0, color: "var(--color-text-secondary)" }}>{t.trainer.threadEmpty}</p>
      ) : (
        <ol
          aria-live="polite"
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          {msgs.data.map((m) => (
            <li
              key={m.message_id}
              style={{
                alignSelf: m.mine ? "flex-end" : "flex-start",
                maxWidth: "75%",
                display: "flex",
                flexDirection: "column",
                alignItems: m.mine ? "flex-end" : "flex-start",
              }}
            >
              <span
                style={{
                  padding: "10px 14px",
                  borderRadius: 16,
                  whiteSpace: "pre-wrap",
                  background: m.mine ? "var(--color-brand)" : "var(--color-subtle)",
                  color: m.mine ? "#fff" : "inherit",
                }}
              >
                {m.body}
              </span>
              <span style={{ fontSize: 11, color: "var(--color-text-secondary)" }}>{time(m.created_at)}</span>
            </li>
          ))}
        </ol>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (draft.trim()) send.mutate(draft.trim());
        }}
        style={{ display: "flex", gap: 8, alignItems: "flex-end" }}
      >
        <label style={{ flex: 1, display: "flex", flexDirection: "column", gap: 4 }}>
          <span className="visually-hidden">{t.trainer.compose}</span>
          <textarea
            value={draft}
            maxLength={2000}
            rows={2}
            placeholder={t.trainer.compose}
            onChange={(e) => setDraft(e.target.value)}
            style={{
              font: "inherit",
              padding: 12,
              borderRadius: 12,
              border: "1px solid var(--color-line-input)",
              background: "var(--color-card)",
              color: "inherit",
              resize: "vertical",
            }}
          />
        </label>
        <Button type="submit" loading={send.isPending} disabled={!draft.trim()}>
          {t.trainer.send}
        </Button>
      </form>
      {error && <div role="alert">{error}</div>}
    </Card>
  );
}
