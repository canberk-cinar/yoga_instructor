import { ApiError, unwrap } from "@forma/shared/api";
import {
  type LocalParticipant,
  type Participant,
  type RemoteParticipant,
  Room as LkRoom,
  RoomEvent,
  Track,
} from "livekit-client";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Page } from "../../components/Page/Page";
import { LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useT } from "../../lib/i18n";

type Info = { title: string; other_name?: string | null; note?: string | null };
type Line = { mine: boolean; from: string; text: string };

/** One participant's camera, attached to a <video> element. */
function Tile({ p, big, label }: { p: Participant; big?: boolean; label: string }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [, force] = useState(0);
  useEffect(() => {
    const rerender = () => force((n) => n + 1);
    p.on("trackSubscribed", rerender)
      .on("trackUnsubscribed", rerender)
      .on("trackMuted", rerender)
      .on("trackUnmuted", rerender)
      .on("localTrackPublished", rerender);
    return () => {
      p.off("trackSubscribed", rerender)
        .off("trackUnsubscribed", rerender)
        .off("trackMuted", rerender)
        .off("trackUnmuted", rerender)
        .off("localTrackPublished", rerender);
    };
  }, [p]);
  const pub = p.getTrackPublication(Track.Source.Camera);
  const track = pub?.track;
  useEffect(() => {
    const el = ref.current;
    if (!el || !track) return;
    track.attach(el);
    return () => void track.detach(el);
  }, [track]);
  const on = !!track && !pub?.isMuted;
  return (
    <figure
      style={{
        margin: 0,
        position: "relative",
        borderRadius: big ? 20 : 14,
        overflow: "hidden",
        background: "#22262A",
        height: big ? 460 : 120,
        width: big ? "100%" : 176,
      }}
    >
      <video
        ref={ref}
        autoPlay
        playsInline
        muted={p.isLocal}
        style={{ width: "100%", height: "100%", objectFit: "cover", display: on ? "block" : "none" }}
      />
      {!on && (
        <span
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            display: "grid",
            placeItems: "center",
            color: "#fff",
            fontSize: big ? 40 : 18,
            fontWeight: 600,
          }}
        >
          {(p.name || "?").trim()[0]?.toLocaleUpperCase("tr")}
        </span>
      )}
      <figcaption
        style={{
          position: "absolute",
          left: 10,
          bottom: 10,
          padding: "4px 10px",
          borderRadius: 10,
          background: "rgba(0,0,0,0.5)",
          color: "#fff",
          fontSize: 13,
        }}
      >
        {label}
      </figcaption>
    </figure>
  );
}

/** Design: WebLiveRoom. Media flows browser ↔ LiveKit; nothing is recorded; chat uses the data channel. */
export default function Room() {
  const t = useT();
  const navigate = useNavigate();
  const { kind, id } = useParams() as { kind: "booking" | "class"; id: string };
  const room = useRef<LkRoom | null>(null);
  const [state, setState] = useState<"loading" | "connected" | "error">("loading");
  const [error, setError] = useState<string>("");
  const [info, setInfo] = useState<Info | null>(null);
  const [people, setPeople] = useState<RemoteParticipant[]>([]);
  const [me, setMe] = useState<LocalParticipant | null>(null);
  const [mic, setMic] = useState(true);
  const [cam, setCam] = useState(true);
  const [tab, setTab] = useState<"plan" | "chat">("plan");
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState("");
  const back = kind === "booking" ? "/bookings" : "/live";

  useEffect(() => {
    let live = true;
    const r = new LkRoom({ adaptiveStream: true, dynacast: true });
    room.current = r;
    const sync = () => live && setPeople([...r.remoteParticipants.values()]);
    r.on(RoomEvent.ParticipantConnected, sync).on(RoomEvent.ParticipantDisconnected, sync);
    r.on(RoomEvent.DataReceived, (payload, from) => {
      const text = new TextDecoder().decode(payload).slice(0, 500);
      if (live) setLines((l) => [...l, { mine: false, from: from?.name ?? "", text }]);
    });
    (async () => {
      try {
        const path =
          kind === "class"
            ? "/api/v1/rooms/class/{class_id}/token"
            : "/api/v1/rooms/booking/{booking_id}/token";
        const params = kind === "class" ? { class_id: id } : { booking_id: id };
        const tok = await unwrap(
          api.POST(path as "/api/v1/rooms/class/{class_id}/token", {
            params: { path: params as { class_id: string } },
          }),
        );
        if (!live) return;
        setInfo(tok);
        await r.connect(tok.url, tok.token);
        if (!live) return;
        await r.localParticipant.enableCameraAndMicrophone().catch(() => undefined); // permission denied: join without media
        setMe(r.localParticipant);
        setMic(r.localParticipant.isMicrophoneEnabled);
        setCam(r.localParticipant.isCameraEnabled);
        sync();
        setState("connected");
      } catch (err) {
        if (!live) return;
        const status = err instanceof ApiError ? err.status : 0;
        setError(status === 503 ? t.live.notConfigured : status === 409 ? t.live.tooEarly : t.live.roomError);
        setState("error");
      }
    })();
    return () => {
      live = false;
      void r.disconnect();
    };
    // one connection per room page
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, id]);

  async function toggle(what: "mic" | "cam") {
    const lp = room.current?.localParticipant;
    if (!lp) return;
    if (what === "mic") {
      await lp.setMicrophoneEnabled(!mic);
      setMic(!mic);
    } else {
      await lp.setCameraEnabled(!cam);
      setCam(!cam);
    }
  }

  async function send() {
    const text = draft.trim().slice(0, 500);
    if (!text || !room.current) return;
    await room.current.localParticipant.publishData(new TextEncoder().encode(text), { reliable: true });
    setLines((l) => [...l, { mine: true, from: t.live.you, text }]);
    setDraft("");
  }

  async function leave() {
    await room.current?.disconnect();
    void navigate(back);
  }

  if (state === "loading")
    return (
      <Page title={t.live.roomTitle}>
        <LoadingState label={t.live.connecting} />
      </Page>
    );
  if (state === "error")
    return (
      <Page title={t.live.roomTitle}>
        <Card as="section" role="alert">
          <p style={{ margin: 0 }}>{error}</p>
          <Link to={back}>{back === "/live" ? t.live.title : t.booking.myBookings}</Link>
        </Card>
      </Page>
    );

  const main = people[0];
  return (
    <Page title={info?.title ?? t.live.roomTitle} heading={null}>
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 12,
          alignItems: "flex-end",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <Link to={back} style={{ fontSize: 14, color: "var(--color-text-secondary)" }}>
            ‹ {back === "/live" ? t.live.title : t.booking.myBookings}
          </Link>
          <h1 style={{ fontSize: 28 }}>
            {t.live.roomTitle} · {info?.other_name ?? info?.title}
          </h1>
        </div>
        <span
          role="status"
          style={{
            fontSize: 13,
            fontWeight: 600,
            padding: "7px 12px",
            borderRadius: 999,
            background: "var(--color-brand-light)",
            color: "var(--color-brand-on-light)",
          }}
        >
          {t.live.connected}
        </span>
      </header>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "flex-start" }}>
        <section
          aria-label={t.live.roomTitle}
          style={{ flex: "3 1 620px", minWidth: 0, display: "flex", flexDirection: "column", gap: 12 }}
        >
          <div style={{ position: "relative" }}>
            {main ? (
              <Tile p={main} big label={main.name || ""} />
            ) : (
              <div
                style={{
                  height: 460,
                  borderRadius: 20,
                  background: "#22262A",
                  color: "#fff",
                  display: "grid",
                  placeItems: "center",
                }}
              >
                {t.live.waitingOthers}
              </div>
            )}
            {me && (
              <div style={{ position: "absolute", right: 16, bottom: 16 }}>
                <Tile p={me} label={`${t.live.you} · ${cam ? t.live.camOn : t.live.camOff}`} />
              </div>
            )}
          </div>
          {people.length > 1 && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {people.slice(1).map((p) => (
                <Tile key={p.identity} p={p} label={p.name || ""} />
              ))}
            </div>
          )}
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 10,
              alignItems: "center",
              background: "var(--color-card)",
              border: "1px solid var(--color-line)",
              borderRadius: 16,
              padding: "12px 14px",
            }}
          >
            <Button variant="secondary" aria-pressed={mic} onClick={() => void toggle("mic")}>
              {mic ? t.live.micOn : t.live.micOff}
            </Button>
            <Button variant="secondary" aria-pressed={cam} onClick={() => void toggle("cam")}>
              {cam ? t.live.camOn : t.live.camOff}
            </Button>
            <span style={{ flex: 1, fontSize: 12, color: "var(--color-text-secondary)" }}>
              {t.live.privacy}
            </span>
            <Button
              variant="secondary"
              onClick={() => void leave()}
              style={{ color: "var(--color-warning-text)" }}
            >
              {t.live.leaveRoom}
            </Button>
          </div>
        </section>
        <aside
          style={{
            flex: "2 1 320px",
            minWidth: 0,
            background: "var(--color-card)",
            border: "1px solid var(--color-line)",
            borderRadius: 20,
            padding: 20,
            display: "flex",
            flexDirection: "column",
            gap: 14,
          }}
        >
          <div
            role="tablist"
            aria-label={t.live.roomTitle}
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              padding: 3,
              background: "var(--color-subtle)",
              borderRadius: 10,
            }}
          >
            {(["plan", "chat"] as const).map((k) => (
              <button
                key={k}
                role="tab"
                aria-selected={tab === k}
                onClick={() => setTab(k)}
                style={{
                  height: 38,
                  borderRadius: 8,
                  border: 0,
                  background: tab === k ? "var(--color-card)" : "transparent",
                  color: "inherit",
                  font: "inherit",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                {k === "plan" ? t.live.plan : t.live.chat}
              </button>
            ))}
          </div>
          {tab === "plan" ? (
            <p
              role="tabpanel"
              style={{
                margin: 0,
                padding: "12px 14px",
                borderRadius: 14,
                background: "var(--color-subtle)",
                fontSize: 14,
              }}
            >
              {info?.note || t.live.noNote}
            </p>
          ) : (
            <div role="tabpanel" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <ol
                aria-live="polite"
                style={{
                  margin: 0,
                  padding: 0,
                  listStyle: "none",
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                  maxHeight: 320,
                  overflow: "auto",
                }}
              >
                {lines.map((l, i) => (
                  <li
                    key={i}
                    style={{
                      alignSelf: l.mine ? "flex-end" : "flex-start",
                      maxWidth: 260,
                      padding: "10px 12px",
                      borderRadius: 14,
                      fontSize: 14,
                      background: l.mine ? "var(--color-text)" : "var(--color-subtle)",
                      color: l.mine ? "var(--color-card)" : "inherit",
                    }}
                  >
                    {!l.mine && <strong style={{ display: "block", fontSize: 12 }}>{l.from}</strong>}
                    {l.text}
                  </li>
                ))}
              </ol>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void send();
                }}
                style={{ display: "flex", gap: 8 }}
              >
                <input
                  aria-label={t.live.chatLabel}
                  placeholder={t.live.chatPlaceholder}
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
                <Button type="submit" disabled={!draft.trim()}>
                  {t.live.send}
                </Button>
              </form>
              <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.live.chatNote}</span>
            </div>
          )}
        </aside>
      </div>
    </Page>
  );
}
