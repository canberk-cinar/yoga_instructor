/** Step 3 of the shorts studio: trim, texts, sound and who appears, then render the clip. */
import { type Schemas, unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Checkbox, Notice, Segmented } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { Preview } from "./Preview";

export type Range = { start: number; end: number; title: string };

export function ClipEditor({ source, initial }: { source: Schemas["SourceOut"]; initial: Range }) {
  const t = useT();
  const s = t.studio.shorts;
  const qc = useQueryClient();
  const [start, setStart] = useState(Math.round(initial.start));
  const [end, setEnd] = useState(Math.round(initial.end));
  const [title, setTitle] = useState(initial.title.slice(0, 120));
  const [hook, setHook] = useState("");
  const [caption, setCaption] = useState("");
  const [look, setLook] = useState<"bold" | "minimal" | "none">("bold");
  const [audio, setAudio] = useState<"original" | "muted">("original");
  const [solo, setSolo] = useState(true);
  const [members, setMembers] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const students = useQuery({
    queryKey: ["shorts-students"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/shorts/students")),
  });
  const duration = source.duration_s ?? 0;
  const len = Math.round(end - start);
  const ok =
    len >= 10 &&
    len <= 60 &&
    end <= duration + 0.5 &&
    title.trim().length >= 2 &&
    (solo || members.length > 0);

  async function create() {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/shorts/sources/{source_id}/clips", {
          params: { path: { source_id: source.source_id } },
          body: {
            title: title.trim(),
            start_s: start,
            end_s: end,
            hook: hook.trim(),
            caption: caption.trim(),
            style: look,
            audio,
            solo,
            member_ids: solo ? [] : members,
          },
        }),
      );
      setNote(s.created);
      await qc.invalidateQueries({ queryKey: ["shorts-clips"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <Text variant="h3">{s.edit}</Text>
      {source.preview_url ? (
        <Preview path={source.preview_url} label={title} start={start} end={end} muted />
      ) : null}
      {hook && look !== "none" ? (
        <Text variant="bodyStrong" style={styles.center}>
          {hook}
        </Text>
      ) : null}
      {caption && look !== "none" ? (
        <Text variant="label" tone="secondary" style={styles.center}>
          {caption}
        </Text>
      ) : null}
      <View style={styles.trim}>
        <Seconds label={s.start} value={start} onChange={setStart} />
        <Seconds label={s.end} value={end} onChange={setEnd} />
      </View>
      <Text variant="bodyStrong" tone={len >= 10 && len <= 60 ? "brand" : "warning"}>
        {fill(s.length, { n: len })}
      </Text>
      <Field label={s.clipTitle} value={title} maxLength={120} onChangeText={setTitle} />
      <Field label={s.hook} value={hook} maxLength={80} onChangeText={setHook} />
      <Field label={s.caption} value={caption} maxLength={120} onChangeText={setCaption} />
      <Text variant="label">{s.style}</Text>
      <Segmented
        label={s.style}
        value={look}
        onChange={setLook}
        options={[
          ["bold", s.style_bold],
          ["minimal", s.style_minimal],
          ["none", s.style_none],
        ]}
      />
      <Text variant="label">{s.audio}</Text>
      <Segmented
        label={s.audio}
        value={audio}
        onChange={setAudio}
        options={[
          ["original", s.audio_original],
          ["muted", s.audio_muted],
        ]}
      />
      <Text variant="label">{s.who}</Text>
      <Checkbox checked={solo} onChange={setSolo}>
        {s.solo}
      </Checkbox>
      {!solo ? (
        students.data?.length ? (
          <>
            <Text variant="label">{s.askConsent}</Text>
            {students.data.map((m) => (
              <Checkbox
                key={m.user_id}
                checked={members.includes(m.user_id)}
                onChange={(on) =>
                  setMembers((xs) => (on ? [...xs, m.user_id] : xs.filter((x) => x !== m.user_id)))
                }
              >
                {m.name}
              </Checkbox>
            ))}
          </>
        ) : (
          <Text tone="secondary">{s.noStudents}</Text>
        )
      ) : null}
      <Text variant="small" tone="secondary">
        {s.consentNote}
      </Text>
      {error ? <Notice>{error}</Notice> : null}
      {note ? <Notice tone="ok">{note}</Notice> : null}
      <Button label={s.create} loading={busy} disabled={!ok} onPress={() => void create()} />
    </Card>
  );
}

/** Typed, not stepped: a lesson video can be an hour long. */
function Seconds({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <View style={styles.half}>
      <Field
        label={label}
        value={String(value)}
        keyboardType="number-pad"
        maxLength={5}
        selectTextOnFocus
        onChangeText={(v) => onChange(Number(v.replace(/\D/g, "")))}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  center: { textAlign: "center" },
  trim: { flexDirection: "row", gap: 12 },
  half: { flex: 1 },
});
