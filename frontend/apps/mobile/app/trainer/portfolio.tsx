/** MobilePortfolioEdit: photo, profile, prices, gyms and publishing. */
import { unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";
import { errorText } from "@forma/shared/domain";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { TrainerPhoto } from "../../src/booking/TrainerPhoto";
import { Button } from "../../src/components/Button";
import { Field } from "../../src/components/Field";
import { Notice, Segmented, Stepper } from "../../src/components/Form";
import { StateScreen } from "../../src/components/StateScreen";
import { Card, Chip, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";
import { useCatalog } from "../../src/lib/catalog";
import type { PhotoSource } from "../../src/lib/photos";
import { GymPicker } from "../../src/trainer/GymPicker";
import { pickImage, uploadPortfolioPhoto } from "../../src/trainer/upload";

type Profile = Schemas["TrainerProfileOut"];
type Place = "online" | "in_person" | "both";

/** The form holds text; empty means "not set". */
const formOf = (p: Profile) => ({
  display_name: p.display_name,
  headline: p.headline,
  bio: p.bio,
  branches: p.branches,
  experience_years: p.experience_years,
  place: p.place as Place,
  city: p.city ?? "",
  price_online: p.price_online ? String(p.price_online) : "",
  price_in_person: p.price_in_person ? String(p.price_in_person) : "",
});
type Form = ReturnType<typeof formOf>;

export default function Portfolio() {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const catalog = useCatalog();
  const profile = useQuery({
    queryKey: ["my-trainer-profile"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/profile")),
  });
  const [draft, setDraft] = useState<Form | null>(null);
  const [busy, setBusy] = useState<"save" | "publish" | "photo" | null>(null);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const p = profile.data;
  if (!p)
    return (
      <Screen>
        <StateScreen kind={profile.isError ? "error" : "loading"} onAction={() => void profile.refetch()} />
      </Screen>
    );
  const d = draft ?? formOf(p);
  const set = (patch: Partial<Form>) => {
    setDraft({ ...d, ...patch });
    setDone(false);
  };
  const keep = (next: Profile) => {
    qc.setQueryData(["my-trainer-profile"], next);
    void qc.invalidateQueries({ queryKey: ["trainer", next.user_id] });
  };

  const patch = async (kind: "save" | "publish", body: Schemas["TrainerProfileIn"]) => {
    setBusy(kind);
    setError(null);
    try {
      keep(await unwrap(api.PATCH("/api/v1/trainer/profile", { body })));
      if (kind === "save") {
        setDraft(null);
        setDone(true);
      }
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };
  const save = () =>
    patch("save", {
      ...d,
      city: d.city.trim() || null,
      price_online: d.price_online ? Number(d.price_online) : null,
      price_in_person: d.price_in_person ? Number(d.price_in_person) : null,
    });

  const photo = async (source: PhotoSource) => {
    setError(null);
    const file = await pickImage(source);
    if (file === "denied") return setError(t.mobile.cameraDenied);
    if (!file) return;
    setBusy("photo");
    try {
      keep(await uploadPortfolioPhoto(file));
      await qc.resetQueries({ queryKey: ["trainer-photo", p.user_id] });
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };

  const price = (label: string, value: string, field: "price_online" | "price_in_person") => (
    <Field
      label={label}
      value={value}
      onChangeText={(v) => set({ [field]: v.replace(/\D/g, "") })}
      keyboardType="number-pad"
      maxLength={5}
    />
  );

  return (
    <Screen>
      <Text variant="title">{t.trainer.profileTitle}</Text>
      <Card>
        <Text tone="body">{p.published ? t.trainer.publishedNote : t.trainer.draftNote}</Text>
        <Button
          label={p.published ? t.trainer.unpublish : t.trainer.publish}
          variant={p.published ? "secondary" : "primary"}
          loading={busy === "publish"}
          onPress={() => void patch("publish", { published: !p.published })}
        />
        <Button
          label={t.trainer.preview}
          variant="ghost"
          onPress={() => router.push(`/trainers/${p.user_id}`)}
        />
      </Card>
      {error ? <Notice>{error}</Notice> : null}

      <Card>
        <View style={styles.row}>
          <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} size={72} />
          <Text variant="label" tone="secondary" style={styles.fill}>
            {t.trainer.photoHint}
          </Text>
        </View>
        {(["camera", "library"] as const).map((source) => (
          <Button
            key={source}
            label={source === "camera" ? t.mobile.camera : t.mobile.gallery}
            variant="secondary"
            loading={busy === "photo"}
            onPress={() => void photo(source)}
          />
        ))}
      </Card>

      <Field
        label={t.trainer.displayName}
        value={d.display_name}
        onChangeText={(v) => set({ display_name: v })}
        maxLength={80}
      />
      <Field
        label={t.trainer.headline}
        value={d.headline}
        onChangeText={(v) => set({ headline: v })}
        maxLength={120}
      />
      <Field
        label={t.trainer.about}
        value={d.bio}
        onChangeText={(v) => set({ bio: v })}
        maxLength={1200}
        multiline
      />
      <Text variant="bodyStrong">{t.trainer.years}</Text>
      <Stepper
        label={t.trainer.years}
        value={d.experience_years}
        min={0}
        max={60}
        onChange={(v) => set({ experience_years: v })}
      />
      <Field label={t.trainer.city} value={d.city} onChangeText={(v) => set({ city: v })} maxLength={60} />
      {price(t.booking.priceOnline, d.price_online, "price_online")}
      {price(t.booking.priceInPerson, d.price_in_person, "price_in_person")}
      <Text variant="bodyStrong">{t.trainer.place}</Text>
      <Segmented
        label={t.trainer.place}
        value={d.place}
        onChange={(v) => set({ place: v })}
        options={[
          ["online", t.trainer.place_online],
          ["in_person", t.trainer.place_in_person],
          ["both", t.trainer.place_both],
        ]}
      />
      <View style={styles.chips}>
        {catalog.data?.branches.map((b) => {
          const mine = (x: string) => x === b.slug || x.startsWith(`${b.slug}:`);
          const on = d.branches.some(mine);
          return (
            <Chip
              key={b.slug}
              label={b.tr}
              selected={on}
              onPress={() =>
                set({ branches: on ? d.branches.filter((x) => !mine(x)) : [...d.branches, b.slug] })
              }
            />
          );
        })}
      </View>
      {done ? <Notice tone="ok">{t.trainer.saved}</Notice> : null}
      <Button
        label={t.trainer.save}
        disabled={!draft || !d.branches.length || d.display_name.trim().length < 2}
        loading={busy === "save"}
        onPress={() => void save()}
      />

      <GymPicker selected={p.gyms} onSaved={keep} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: { flexDirection: "row", alignItems: "center", gap: 12 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
});
