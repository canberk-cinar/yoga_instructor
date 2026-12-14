/** The trainer's clips: render state, consent counts, preview, portfolio switch, share, delete. */
import { type Schemas, unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Checkbox, Notice } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { useTheme } from "../theme";
import { Preview } from "./Preview";
import { shareClip } from "./upload";

export const busyStatus = (s: string) =>
  s === "uploaded" || s === "analyzing" || s === "queued" || s === "rendering";

export function Clips() {
  const t = useT();
  const s = t.studio.shorts;
  const { c } = useTheme();
  const qc = useQueryClient();
  const [watching, setWatching] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const clips = useQuery({
    queryKey: ["shorts-clips"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/clips")),
    refetchInterval: (q) => (q.state.data?.some((x) => busyStatus(x.status)) ? 3000 : false),
  });

  async function act(id: string, fn: () => Promise<unknown>) {
    setBusy(id);
    setError(null);
    try {
      await fn();
      await qc.invalidateQueries({ queryKey: ["shorts-clips"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  }
  const path = (id: string) => ({ params: { path: { clip_id: id } } });
  async function remove(clip: Schemas["ClipOut"]) {
    if (!(await confirm(fill(t.mobile.deleteEntry, { what: clip.title }), s.remove, t.settings.cancel)))
      return;
    await act(clip.clip_id, () =>
      unwrap(api.DELETE("/api/v1/trainer/shorts/clips/{clip_id}", path(clip.clip_id))),
    );
  }

  return (
    <Card>
      <Text variant="h3">{s.clips}</Text>
      {error ? <Notice>{error}</Notice> : null}
      {!clips.data?.length ? <Text tone="secondary">{s.noClips}</Text> : null}
      {clips.data?.map((clip) => (
        <View key={clip.clip_id} style={[styles.clip, { borderTopColor: c.line }]}>
          <Text variant="bodyStrong">{clip.title}</Text>
          <Text variant="small" tone="secondary">
            {[
              s[`clip_${clip.status as "ready"}`],
              fill(s.length, { n: Math.round(clip.end_s - clip.start_s) }),
              clip.solo
                ? null
                : fill(s.consents, { a: clip.consents?.approved ?? 0, n: clip.consents_requested }),
            ]
              .filter(Boolean)
              .join(" · ")}
          </Text>
          {clip.consents?.declined ? (
            <Text variant="small" tone="warning">
              {fill(s.declined, { n: clip.consents.declined })}
            </Text>
          ) : null}
          {watching === clip.clip_id && clip.video_url ? (
            <Preview path={clip.video_url} label={clip.title} />
          ) : null}
          {clip.video_url && watching !== clip.clip_id ? (
            <Button
              label={t.studio.play}
              a11yLabel={`${t.studio.play}: ${clip.title}`}
              variant="secondary"
              onPress={() => setWatching(clip.clip_id)}
            />
          ) : null}
          {clip.publishable ? (
            <Checkbox
              checked={clip.portfolio}
              onChange={(on) =>
                void act(clip.clip_id, () =>
                  unwrap(
                    api.PATCH("/api/v1/trainer/shorts/clips/{clip_id}", {
                      ...path(clip.clip_id),
                      body: { portfolio: on },
                    }),
                  ),
                )
              }
            >
              {s.portfolio}
            </Checkbox>
          ) : null}
          {clip.download_url ? (
            <Button
              label={s.download}
              a11yLabel={`${s.download}: ${clip.title}`}
              loading={busy === clip.clip_id}
              onPress={() => void act(clip.clip_id, () => shareClip(clip.clip_id, clip.download_url!))}
            />
          ) : null}
          <Button
            label={s.remove}
            a11yLabel={`${s.remove}: ${clip.title}`}
            variant="ghost"
            onPress={() => void remove(clip)}
          />
        </View>
      ))}
      <Text variant="small" tone="secondary">
        {s.publishNote}
      </Text>
    </Card>
  );
}

const styles = StyleSheet.create({
  clip: { gap: 8, paddingTop: 12, borderTopWidth: 1 },
});
