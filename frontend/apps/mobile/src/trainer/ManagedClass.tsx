/** One class of the trainer. */
import { unwrap } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Checkbox, Notice } from "../components/Form";
import { Card } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { useLessonTime } from "../lib/lesson";
import { EnterRoom } from "../live/EnterRoom";

export function ManagedClass({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const time = useLessonTime();
  const q = useQuery({
    queryKey: ["trainer-class", id],
    queryFn: () => unwrap(api.GET("/api/v1/classes/{class_id}", { params: { path: { class_id: id } } })),
    refetchInterval: 60_000,
  });
  const [canceling, setCanceling] = useState(false);
  const [reason, setReason] = useState("");
  const [present, setPresent] = useState<Set<string> | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [now] = useState(() => Date.now());
  const c = q.data;
  if (!c) return null;
  const started = new Date(c.starts_at).getTime() <= now;
  const people = c.participants ?? [];
  const attendees = present ?? new Set(people.filter((p) => p.attended).map((p) => p.member_id));
  const path = { class_id: id };

  const run = async (call: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await call();
      setNote(done ?? null);
      await qc.invalidateQueries({ queryKey: ["trainer-class", id] });
      await qc.invalidateQueries({ queryKey: ["trainer-classes"] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <Text variant="h3">{c.title}</Text>
      <Text variant="small" tone={c.status === "scheduled" ? "brand" : "secondary"}>
        {t.live[`status_${c.status as "scheduled"}`]}
      </Text>
      <Text variant="label" tone="body">
        {[
          time.when(c.starts_at),
          c.mode === "online" ? t.booking.mode_online : c.gym?.name,
          fill(t.live.spots, { n: c.enrolled, cap: c.capacity }),
          c.waitlisted ? fill(t.live.waitlist, { n: c.waitlisted }) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </Text>
      {error ? <Notice>{error}</Notice> : null}
      {note ? <Notice tone="ok">{note}</Notice> : null}
      {c.status === "scheduled" ? (
        <>
          {c.mode === "online" ? <EnterRoom kind="class" id={id} open={c.room_open} /> : null}
          <Button
            label={t.live.remind}
            variant="secondary"
            disabled={busy}
            onPress={() =>
              void run(
                () => unwrap(api.POST("/api/v1/trainer/classes/{class_id}/remind", { params: { path } })),
                t.live.reminded,
              )
            }
          />
          {!canceling ? (
            <Button label={t.live.cancel} variant="ghost" onPress={() => setCanceling(true)} />
          ) : (
            <>
              <Field label={t.live.cancelReason} value={reason} onChangeText={setReason} maxLength={200} />
              <Button
                label={t.live.cancelYes}
                variant="secondary"
                disabled={reason.trim().length < 3}
                loading={busy}
                onPress={() =>
                  void run(() =>
                    unwrap(
                      api.POST("/api/v1/trainer/classes/{class_id}/cancel", {
                        params: { path },
                        body: { reason: reason.trim() },
                      }),
                    ),
                  )
                }
              />
            </>
          )}
        </>
      ) : null}
      {people.length ? (
        <>
          <Text variant="bodyStrong">
            {t.live.participants} ({people.length})
          </Text>
          {people.map((p) =>
            started && p.status === "enrolled" ? (
              <Checkbox
                key={p.member_id}
                checked={attendees.has(p.member_id)}
                onChange={(v) => {
                  const next = new Set(attendees);
                  if (v) next.add(p.member_id);
                  else next.delete(p.member_id);
                  setPresent(next);
                }}
              >
                {`${p.name} · ${t.live.attended}`}
              </Checkbox>
            ) : (
              <Text key={p.member_id} variant="label">
                {p.name} · {p.status === "enrolled" ? t.live.enrolled : t.live.waitlisted}
              </Text>
            ),
          )}
          {started ? (
            <Button
              label={t.live.saveAttendance}
              disabled={!present}
              loading={busy}
              onPress={() =>
                void run(async () => {
                  await unwrap(
                    api.PUT("/api/v1/trainer/classes/{class_id}/attendance", {
                      params: { path },
                      body: { present: [...attendees] },
                    }),
                  );
                  setPresent(null);
                }, t.trainer.saved)
              }
            />
          ) : null}
        </>
      ) : null}
    </Card>
  );
}
