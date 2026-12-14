/** Gyms where the trainer teaches in person, searched by name in the OpenStreetMap-based list. */
import { unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Notice } from "../components/Form";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";

export function GymPicker({
  selected,
  onSaved,
}: {
  selected: Array<{ gym_id: string; name: string }> | undefined;
  onSaved: (profile: Schemas["TrainerProfileOut"]) => void;
}) {
  const t = useT();
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const found = useQuery({
    queryKey: ["gym-search", q],
    enabled: q.trim().length >= 2,
    queryFn: () => unwrap(api.GET("/api/v1/gyms", { params: { query: { q: q.trim(), limit: 20 } } })),
  });
  const gyms = selected ?? [];
  const ids = gyms.map((g) => g.gym_id);
  const save = async (next: string[]) => {
    setError(null);
    try {
      onSaved(await unwrap(api.PUT("/api/v1/trainer/gyms", { body: { gym_ids: next } })));
      setQ("");
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    }
  };
  return (
    <Card>
      <Text variant="h3">{t.booking.myGyms}</Text>
      {gyms.map((g) => (
        <Chip
          key={g.gym_id}
          label={`${g.name} ×`}
          selected
          onPress={() => void save(ids.filter((x) => x !== g.gym_id))}
        />
      ))}
      <Field
        label={t.booking.gymSearch}
        hint={t.booking.gymSearchHint}
        value={q}
        onChangeText={setQ}
        maxLength={80}
      />
      {found.data
        ?.filter((g) => !ids.includes(g.gym_id))
        .map((g) => (
          <Button
            key={g.gym_id}
            label={`+ ${[g.name, g.district].filter(Boolean).join(" · ")}`}
            variant="ghost"
            disabled={ids.length >= 10}
            onPress={() => void save([...ids, g.gym_id])}
          />
        ))}
      {error ? <Notice>{error}</Notice> : null}
      <Text variant="small" tone="secondary">
        {t.booking.attribution}
      </Text>
    </Card>
  );
}
