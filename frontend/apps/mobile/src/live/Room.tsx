/**
 * MobileLiveRoom. Media flows phone ↔ LiveKit; nothing is recorded; chat uses the data channel.
 * LiveKit is a native module: Expo Go does not have it, so it is loaded only when a room is opened.
 */
import type { Schemas } from "@forma/shared/api";
import type * as LiveKit from "@livekit/react-native";
import Constants from "expo-constants";
import { useKeepAwake } from "expo-keep-awake";
import type * as Client from "livekit-client";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Segmented } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { useT } from "../lib/auth";
import { radius } from "../theme";
import { roomError, type RoomKind, roomToken } from "./token";

type Sdk = { native: typeof LiveKit; client: typeof Client };
type Line = { mine: boolean; from: string; text: string };

function load(): Sdk | null {
  if (Constants.executionEnvironment === "storeClient") return null; // Expo Go
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports -- loaded only where it exists
    const native = require("@livekit/react-native") as typeof LiveKit;
    native.registerGlobals(); // before livekit-client is evaluated
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    return { native, client: require("livekit-client") as typeof Client };
  } catch {
    return null;
  }
}

/** One participant: the camera, or the first letter of the name while it is off. */
function Tile({ sdk, p, big, label }: { sdk: Sdk; p: Client.Participant; big?: boolean; label: string }) {
  const source = sdk.client.Track.Source.Camera;
  const publication = p.getTrackPublication(source);
  const on = !!publication?.track && !publication.isMuted;
  const { VideoTrack } = sdk.native;
  return (
    <View style={[styles.tile, big ? styles.big : styles.small]}>
      {on ? (
        <VideoTrack
          trackRef={{ participant: p, publication, source }}
          style={StyleSheet.absoluteFill}
          mirror={p.isLocal}
          zOrder={big ? 0 : 1}
        />
      ) : (
        <Text variant={big ? "title" : "h3"} color="#FFFFFF">
          {(p.name || "?").trim()[0]?.toLocaleUpperCase("tr")}
        </Text>
      )}
      <View style={styles.caption}>
        <Text variant="small" color="#FFFFFF">
          {label}
        </Text>
      </View>
    </View>
  );
}

export function Room({ kind, id, onLeave }: { kind: RoomKind; id: string; onLeave: () => void }) {
  const t = useT();
  const [sdk] = useState(load);
  if (!sdk) return <StateScreen kind="empty" title={t.mobile.roomUnavailable} />;
  return <Connected sdk={sdk} kind={kind} id={id} onLeave={onLeave} />;
}

function Connected({
  sdk,
  kind,
  id,
  onLeave,
}: {
  sdk: Sdk;
  kind: RoomKind;
  id: string;
  onLeave: () => void;
}) {
  useKeepAwake();
  const t = useT();
  const room = useRef<Client.Room | null>(null);
  const [info, setInfo] = useState<Schemas["RoomTokenOut"] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<{ me: Client.LocalParticipant; people: Client.Participant[] } | null>(
    null,
  );
  const [tab, setTab] = useState<"plan" | "chat">("plan");
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    let live = true;
    const { Room: LkRoom, RoomEvent } = sdk.client;
    const r = new LkRoom({ adaptiveStream: true, dynacast: true });
    room.current = r;
    // Any of these changes what is on screen: take a new snapshot of the room.
    const sync = () =>
      live && setView({ me: r.localParticipant, people: [...r.remoteParticipants.values()] });
    for (const event of [
      RoomEvent.ParticipantConnected,
      RoomEvent.ParticipantDisconnected,
      RoomEvent.TrackSubscribed,
      RoomEvent.TrackUnsubscribed,
      RoomEvent.TrackMuted,
      RoomEvent.TrackUnmuted,
      RoomEvent.LocalTrackPublished,
    ])
      r.on(event, sync);
    r.on(RoomEvent.DataReceived, (payload, from) => {
      const text = new TextDecoder().decode(payload).slice(0, 500);
      if (live) setLines((l) => [...l, { mine: false, from: from?.name ?? "", text }]);
    });
    (async () => {
      try {
        const ticket = await roomToken(kind, id);
        if (!live) return;
        setInfo(ticket);
        await sdk.native.AudioSession.startAudioSession();
        await r.connect(ticket.url, ticket.token);
        if (!live) return;
        await r.localParticipant.enableCameraAndMicrophone().catch(() => undefined); // refused: join without media
        sync();
      } catch (e) {
        if (live) setError(roomError(e, t));
      }
    })();
    return () => {
      live = false;
      void r.disconnect();
      void sdk.native.AudioSession.stopAudioSession();
    };
    // one connection per room screen
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, id]);

  if (error) return <StateScreen kind="empty" title={error} />;
  if (!view) return <StateScreen kind="loading" title={t.live.connecting} />;

  const { me, people } = view;
  const mic = me.isMicrophoneEnabled;
  const cam = me.isCameraEnabled;
  const toggle = async (what: "mic" | "cam") => {
    await (what === "mic" ? me.setMicrophoneEnabled(!mic) : me.setCameraEnabled(!cam)).catch(() => undefined);
    setView({ me, people });
  };
  const send = async () => {
    const text = draft.trim().slice(0, 500);
    if (!text) return;
    await me.publishData(new TextEncoder().encode(text), { reliable: true });
    setLines((l) => [...l, { mine: true, from: t.live.you, text }]);
    setDraft("");
  };

  return (
    <>
      <Text variant="h2">{info?.other_name ?? info?.title}</Text>
      {people[0] ? (
        <Tile sdk={sdk} p={people[0]} big label={people[0].name || ""} />
      ) : (
        <View style={[styles.tile, styles.big]}>
          <Text color="#FFFFFF">{t.live.waitingOthers}</Text>
        </View>
      )}
      <View style={styles.row}>
        <Tile sdk={sdk} p={me} label={`${t.live.you} · ${cam ? t.live.camOn : t.live.camOff}`} />
        {people.slice(1).map((p) => (
          <Tile key={p.identity} sdk={sdk} p={p} label={p.name || ""} />
        ))}
      </View>
      <Button
        label={mic ? t.live.micOn : t.live.micOff}
        variant="secondary"
        onPress={() => void toggle("mic")}
      />
      <Button
        label={cam ? t.live.camOn : t.live.camOff}
        variant="secondary"
        onPress={() => void toggle("cam")}
      />
      <Button
        label={t.live.leaveRoom}
        variant="secondary"
        onPress={() => {
          void room.current?.disconnect();
          onLeave();
        }}
      />
      <Text variant="small" tone="secondary">
        {t.live.privacy}
      </Text>
      <Segmented
        label={t.live.roomTitle}
        value={tab}
        onChange={setTab}
        options={[
          ["plan", t.live.plan],
          ["chat", t.live.chat],
        ]}
      />
      {tab === "plan" ? (
        <Card>
          <Text>{info?.note || t.live.noNote}</Text>
        </Card>
      ) : (
        <Card>
          {lines.map((l, i) => (
            <Text key={i} tone={l.mine ? "secondary" : "body"}>
              {l.mine ? t.live.you : l.from}: {l.text}
            </Text>
          ))}
          <Field label={t.live.chatLabel} value={draft} onChangeText={setDraft} maxLength={500} />
          <Button label={t.live.send} disabled={!draft.trim()} onPress={() => void send()} />
          <Text variant="small" tone="secondary">
            {t.live.chatNote}
          </Text>
        </Card>
      )}
    </>
  );
}

const styles = StyleSheet.create({
  tile: {
    backgroundColor: "#22262A",
    borderRadius: radius.input,
    overflow: "hidden",
    alignItems: "center",
    justifyContent: "center",
  },
  big: { height: 360 },
  small: { width: 112, height: 148 },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  caption: {
    position: "absolute",
    left: 8,
    bottom: 8,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
    backgroundColor: "rgba(0,0,0,0.5)",
  },
});
