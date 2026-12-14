import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Image, StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Notice, Segmented } from "../components/Form";
import { StateScreen } from "../components/StateScreen";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { confirm } from "../lib/confirm";
import { useFormat } from "../lib/format";
import { loadPhoto, pickPhoto, type PhotoSource, uploadPhoto } from "../lib/photos";
import { radius, useTheme } from "../theme";

const POSES = ["front", "side", "back"] as const;
type Pose = (typeof POSES)[number];

function PrivatePhoto({ id, alt }: { id: string; alt: string }) {
  const { c } = useTheme();
  // Dropped soon after the screen closes: private pictures should not linger in memory.
  const photo = useQuery({ queryKey: ["photo", id], queryFn: () => loadPhoto(id), gcTime: 60_000 });
  const frame = [styles.photo, { backgroundColor: c.subtle }];
  return photo.data ? (
    <Image
      source={{ uri: photo.data }}
      accessible
      accessibilityRole="image"
      accessibilityLabel={alt}
      style={frame}
    />
  ) : (
    <View accessible accessibilityRole="image" accessibilityLabel={alt} style={frame} />
  );
}

/** Two dates side by side, and adding a photo from the camera or the gallery. */
export function Photos() {
  const t = useT();
  const qc = useQueryClient();
  const { day, locale } = useFormat();
  const photos = useQuery({
    queryKey: ["photos"],
    queryFn: () => unwrap(api.GET("/api/v1/progress/photos")),
  });
  const [before, setBefore] = useState<string | null>(null);
  const [after, setAfter] = useState<string | null>(null);
  const [pose, setPose] = useState<Pose>("front");
  const [busy, setBusy] = useState<PhotoSource | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "warning"; text: string } | null>(null);
  const poses = t.progress.poses.split("|");
  const poseName = (p: string) => poses[POSES.indexOf(p as Pose)] ?? p;

  const add = async (source: PhotoSource) => {
    setMsg(null);
    setBusy(source);
    try {
      const picked = await pickPhoto(source);
      if (picked === "denied") return setMsg({ tone: "warning", text: t.mobile.cameraDenied });
      if (!picked) return;
      await uploadPhoto(picked, pose);
      // Show the newest pictures again after an upload.
      setBefore(null);
      setAfter(null);
      setMsg({ tone: "ok", text: `${t.progress.saved}: ${day(picked.takenOn)} · ${poseName(pose)}` });
      await qc.invalidateQueries({ queryKey: ["photos"] });
    } catch (e) {
      setMsg({ tone: "warning", text: errorText(e, t.states.errorBody) });
    } finally {
      setBusy(null);
    }
  };

  const remove = async (id: string, label: string) => {
    if (!(await confirm(fill(t.mobile.deleteEntry, { what: label }), t.progress.remove, t.settings.cancel)))
      return;
    try {
      await unwrap(api.DELETE("/api/v1/progress/photos/{photo_id}", { params: { path: { photo_id: id } } }));
      qc.removeQueries({ queryKey: ["photo", id] });
      await qc.invalidateQueries({ queryKey: ["photos"] });
    } catch (e) {
      setMsg({ tone: "warning", text: errorText(e, t.states.errorBody) });
    }
  };

  if (photos.isPending) return <StateScreen kind="loading" compact />;
  if (photos.isError) return <StateScreen kind="error" compact onAction={() => void photos.refetch()} />;
  const list = [...photos.data].sort((x, y) => x.taken_on.localeCompare(y.taken_on));
  const sides = [
    [t.progress.before, list.find((p) => p.photo_id === before) ?? list[0], setBefore],
    [t.progress.after, list.find((p) => p.photo_id === after) ?? list.at(-1), setAfter],
  ] as const;

  return (
    <>
      <Card>
        <Text variant="h3">{t.progress.photos}</Text>
        <Text variant="small" tone="secondary">
          {t.progress.photosLead}
        </Text>
        {!list.length ? <Text>{t.progress.noPhotos}</Text> : null}
        {list.length ? (
          <View style={styles.compare}>
            {sides.map(([side, p]) => {
              if (!p) return null;
              const label = `${day(p.taken_on)} · ${poseName(p.pose)}`;
              return (
                <View key={side} style={styles.side}>
                  <Text variant="bodyStrong">{side}</Text>
                  <PrivatePhoto
                    id={p.photo_id}
                    alt={fill(t.progress.photoAlt, {
                      date: day(p.taken_on),
                      pose: poseName(p.pose).toLocaleLowerCase(locale),
                    })}
                  />
                  <Text variant="small" tone="secondary">
                    {label}
                  </Text>
                  <Button
                    label={t.progress.deletePhoto}
                    variant="ghost"
                    accessibilityHint={`${side}: ${label}`}
                    onPress={() => void remove(p.photo_id, label)}
                  />
                </View>
              );
            })}
          </View>
        ) : null}
        {list.length > 1
          ? sides.map(([side, current, set]) => (
              <View key={side} style={styles.picker} accessibilityLabel={side}>
                <Text variant="label" tone="secondary">
                  {side}
                </Text>
                <View style={styles.chips}>
                  {list.map((p) => (
                    <Chip
                      key={p.photo_id}
                      label={`${day(p.taken_on)} · ${poseName(p.pose)}`}
                      selected={p.photo_id === current?.photo_id}
                      onPress={() => set(p.photo_id)}
                    />
                  ))}
                </View>
              </View>
            ))
          : null}
      </Card>
      <Card>
        <Text variant="h3">{t.progress.addPhoto}</Text>
        <Segmented
          label={t.progress.pose}
          value={pose}
          onChange={setPose}
          options={POSES.map((p, i) => [p, poses[i]!] as [Pose, string])}
        />
        {msg ? <Notice tone={msg.tone}>{msg.text}</Notice> : null}
        <Button
          label={t.mobile.takePhoto}
          loading={busy === "camera"}
          disabled={busy !== null}
          onPress={() => void add("camera")}
        />
        <Button
          label={t.mobile.pickPhoto}
          variant="secondary"
          loading={busy === "library"}
          disabled={busy !== null}
          onPress={() => void add("library")}
        />
      </Card>
    </>
  );
}

const styles = StyleSheet.create({
  compare: { flexDirection: "row", gap: 12 },
  side: { flex: 1, gap: 6 },
  photo: { width: "100%", aspectRatio: 3 / 4, borderRadius: radius.inner },
  picker: { gap: 6 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});
