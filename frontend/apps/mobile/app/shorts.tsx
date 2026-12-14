/** MobileTrainerShorts: a lesson video → suggested moments → 9:16 clips, with member consent. */
import { unwrap } from "@forma/shared/api";
import { defaultRange, errorText, SHORTS_MAX_BYTES } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Choice, Notice } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { Card } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";
import type { PhotoSource } from "../src/lib/photos";
import { ClipEditor, type Range } from "../src/studio/ClipEditor";
import { busyStatus, Clips } from "../src/studio/Clips";
import { pickVideo, uploadVideo, type Video } from "../src/studio/upload";
import { useTheme } from "../src/theme";

const sec = (n: number) => `${Math.floor(n / 60)}:${String(Math.floor(n % 60)).padStart(2, "0")}`;

function Upload({ onDone }: { onDone: (id: string | null) => void }) {
  const t = useT();
  const s = t.studio.shorts;
  const { c } = useTheme();
  const qc = useQueryClient();
  const [video, setVideo] = useState<Video | null>(null);
  const [title, setTitle] = useState("");
  const [pct, setPct] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function pick(source: PhotoSource) {
    setError(null);
    const picked = await pickVideo(source);
    if (picked === "denied") return setError(t.mobile.cameraDenied);
    if (!picked) return;
    if (picked.size && picked.size > SHORTS_MAX_BYTES) return setError(s.tooBig);
    setVideo(picked);
    if (!title) setTitle(picked.name.replace(/\.[^.]+$/, "").slice(0, 120));
  }

  async function send() {
    if (!video) return;
    setError(null);
    setPct(0);
    try {
      const row = await uploadVideo(video, title.trim(), setPct);
      setVideo(null);
      setTitle("");
      await qc.invalidateQueries({ queryKey: ["shorts-sources"] });
      onDone(row.source_id ?? null);
    } catch (e) {
      const status = (e as { status?: number }).status;
      setError(status === 503 ? s.unavailable : errorText(e, t.states.errorBody));
    } finally {
      setPct(null);
    }
  }

  return (
    <View style={styles.gap}>
      <Button label={t.mobile.gallery} variant="secondary" onPress={() => void pick("library")} />
      <Button label={t.mobile.takePhoto} variant="secondary" onPress={() => void pick("camera")} />
      {video ? (
        <>
          <Text variant="label">{video.name}</Text>
          <Field label={s.videoTitle} value={title} maxLength={120} onChangeText={setTitle} />
          <Button
            label={s.upload}
            loading={pct !== null}
            disabled={title.trim().length < 2}
            onPress={() => void send()}
          />
        </>
      ) : null}
      {pct !== null ? (
        <View
          accessible
          accessibilityRole="progressbar"
          accessibilityValue={{ min: 0, max: 100, now: pct }}
          accessibilityLabel={fill(s.uploading, { pct })}
        >
          <Text variant="small">{fill(s.uploading, { pct })}</Text>
          <View style={[styles.track, { backgroundColor: c.line }]}>
            <View style={{ width: `${pct}%`, height: "100%", backgroundColor: c.brand }} />
          </View>
        </View>
      ) : null}
      {error ? <Notice>{error}</Notice> : null}
    </View>
  );
}

function Studio() {
  const t = useT();
  const s = t.studio.shorts;
  const sources = useQuery({
    queryKey: ["shorts-sources"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/sources")),
    refetchInterval: (q) => (q.state.data?.some((x) => busyStatus(x.status)) ? 3000 : false),
  });
  const [picked, setPicked] = useState<string | null>(null);
  const [range, setRange] = useState<Range | null>(null);
  const source = sources.data?.find((x) => x.source_id === picked && x.status === "ready") ?? null;

  return (
    <Page title={t.studio.studioTitle}>
      <Card>
        <Text variant="h3">{s.source}</Text>
        <Text variant="label" tone="secondary">
          {s.sourceLead}
        </Text>
        <Upload
          onDone={(id) => {
            setPicked(id);
            setRange(null);
          }}
        />
        {!sources.data?.length ? <Text tone="secondary">{s.noSources}</Text> : null}
        {sources.data?.map((v) => (
          <Choice
            key={v.source_id}
            title={v.title}
            hint={`${v.duration_s ? sec(v.duration_s) : `${Math.round(v.size_bytes / 1048576)} MB`} · ${s[`status_${v.status as "ready"}`]}`}
            selected={picked === v.source_id}
            disabled={v.status !== "ready"}
            onPress={() => {
              setPicked(v.source_id);
              setRange(v.highlights.length ? null : defaultRange(v));
            }}
          />
        ))}
        <Text variant="small" tone="secondary">
          {s.rawNote}
        </Text>
      </Card>

      <Card>
        <Text variant="h3">{s.highlights}</Text>
        <Text variant="label" tone="secondary">
          {s.highlightsLead}
        </Text>
        {!source ? (
          <Text tone="secondary">{s.pickSource}</Text>
        ) : !source.highlights.length ? (
          <Text tone="secondary">{s.noHighlights}</Text>
        ) : (
          source.highlights.map((h, i) => (
            <Choice
              key={i}
              title={`${sec(h.start)} – ${sec(h.end)} · ${fill(s.score, { n: h.score })}`}
              hint={s[`reason_${h.reason}`]}
              selected={range?.start === h.start && range.end === h.end}
              onPress={() => setRange({ start: h.start, end: h.end, title: `${source.title} · ${i + 1}` })}
            />
          ))
        )}
      </Card>

      {source && range ? (
        <ClipEditor key={`${source.source_id}-${range.start}-${range.end}`} source={source} initial={range} />
      ) : null}
      <Clips />
    </Page>
  );
}

export default function ShortsScreen() {
  return (
    <RequireAccount>
      <Studio />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  gap: { gap: 10 },
  track: { height: 8, borderRadius: 999, overflow: "hidden" },
});
