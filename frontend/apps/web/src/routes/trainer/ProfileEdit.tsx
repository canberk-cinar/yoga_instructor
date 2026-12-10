import { unwrap } from "@forma/shared/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ButtonLink } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Field } from "../../components/Field/Field";
import { Segmented, Stepper } from "../../components/Form/Form";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { Upload } from "../../components/Upload/Upload";
import { ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { multipart } from "../../lib/trainers";
import { errorText } from "../auth/AuthLayout";
import { TrainerPhoto } from "./TrainerPhoto";

type Place = "online" | "in_person" | "both";
type Profile = {
  display_name: string;
  headline: string;
  bio: string;
  branches: string[];
  experience_years: number;
  place: Place;
  city: string | null;
  price_online: number | null;
  price_in_person: number | null;
};

/** Design: WebPortfolioEdit (basics, photo, publish). Gyms and student transformations come later. */
export function ProfileEdit() {
  const t = useT();
  const auth = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const catalog = useCatalog();
  const q = useQuery({
    queryKey: ["my-trainer-profile"],
    queryFn: () => unwrap(api.GET("/api/v1/trainer/profile")),
  });
  const [draft, setDraft] = useState<Profile | null>(null);
  const [busy, setBusy] = useState(false);
  const [photoVersion, setPhotoVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);

  if (q.isPending)
    return (
      <Page title={t.trainer.profileTitle}>
        <LoadingState />
      </Page>
    );
  if (q.isError)
    return (
      <Page title={t.trainer.profileTitle}>
        <ErrorState onRetry={() => void q.refetch()} />
      </Page>
    );
  const p = q.data;
  const d: Profile = draft ?? {
    display_name: p.display_name,
    headline: p.headline,
    bio: p.bio,
    branches: p.branches,
    experience_years: p.experience_years,
    place: p.place as Place,
    city: p.city,
    price_online: p.price_online ?? null,
    price_in_person: p.price_in_person ?? null,
  };
  const set = (patch: Partial<Profile>) => setDraft({ ...d, ...patch });

  async function save(extra: { published?: boolean } = {}) {
    setBusy(true);
    setError(null);
    try {
      const out = await unwrap(
        api.PATCH("/api/v1/trainer/profile", { body: { ...d, city: d.city || null, ...extra } }),
      );
      qc.setQueryData(["my-trainer-profile"], out);
      setDraft(null);
      if ("published" in extra) await auth.reload();
      toast(t.trainer.saved);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  async function photo(file: File | undefined) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      qc.setQueryData(
        ["my-trainer-profile"],
        await unwrap(api.PUT("/api/v1/trainer/profile/photo", { body: form as never, ...multipart })),
      );
      setPhotoVersion((v) => v + 1);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }

  return (
    <Page
      title={t.trainer.profileTitle}
      heading={<Hero title={t.trainer.profileTitle} lead={t.trainer.profileLead} />}
    >
      <Card
        as="section"
        aria-label={t.trainer.publish}
        style={{ flexDirection: "row", alignItems: "center", flexWrap: "wrap", gap: 12 }}
      >
        <span style={{ flex: 1 }}>{p.published ? t.trainer.publishedNote : t.trainer.draftNote}</span>
        <ButtonLink variant="secondary" to={`/trainers/${p.user_id}`}>
          {t.trainer.preview}
        </ButtonLink>
        <Button
          variant={p.published ? "secondary" : "primary"}
          loading={busy}
          onClick={() => void save({ published: !p.published })}
        >
          {p.published ? t.trainer.unpublish : t.trainer.publish}
        </Button>
      </Card>
      {error && (
        <div
          role="alert"
          style={{
            padding: "12px 14px",
            borderRadius: 12,
            background: "var(--color-warning-bg)",
            color: "var(--color-warning-text)",
          }}
        >
          {error}
        </div>
      )}
      <Card as="section" aria-labelledby="basics-h">
        <h2 id="basics-h" style={{ fontSize: 20 }}>
          {t.trainer.photo}
        </h2>
        <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} version={photoVersion} />
          <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start" }}>
            <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>{t.trainer.photoHint}</span>
            <Upload
              label={t.trainer.photo}
              text={p.has_photo ? t.trainer.replace : t.trainer.upload}
              accept="image/jpeg,image/png,image/webp"
              onFile={(f) => void photo(f)}
            />
          </div>
        </div>
        <Field
          label={t.trainer.displayName}
          value={d.display_name}
          maxLength={80}
          onChange={(e) => set({ display_name: e.target.value })}
        />
        <Field
          label={t.trainer.headline}
          value={d.headline}
          maxLength={120}
          onChange={(e) => set({ headline: e.target.value })}
        />
        <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontWeight: 600 }}>{t.trainer.about}</span>
          <textarea
            value={d.bio}
            maxLength={1200}
            rows={6}
            onChange={(e) => set({ bio: e.target.value })}
            style={{
              font: "inherit",
              padding: 12,
              borderRadius: 12,
              border: "1px solid var(--color-line-input)",
              background: "var(--color-card)",
              color: "inherit",
            }}
          />
        </label>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontWeight: 600 }}>{t.trainer.years}</span>
          <Stepper
            label={t.trainer.years}
            value={d.experience_years}
            min={0}
            max={60}
            onChange={(v) => set({ experience_years: v })}
          />
        </div>
        <Field
          label={t.trainer.city}
          value={d.city ?? ""}
          maxLength={60}
          onChange={(e) => set({ city: e.target.value })}
        />
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          <Field
            label={t.booking.priceOnline}
            type="number"
            inputMode="numeric"
            min={50}
            max={20000}
            value={d.price_online ?? ""}
            onChange={(e) => set({ price_online: e.target.value ? Number(e.target.value) : null })}
          />
          <Field
            label={t.booking.priceInPerson}
            type="number"
            inputMode="numeric"
            min={50}
            max={20000}
            value={d.price_in_person ?? ""}
            onChange={(e) => set({ price_in_person: e.target.value ? Number(e.target.value) : null })}
          />
        </div>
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
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {catalog.data?.branches.map((b) => {
            const on = d.branches.some((x) => x === b.slug || x.startsWith(`${b.slug}:`));
            return (
              <Chip
                key={b.slug}
                selected={on}
                onClick={() =>
                  set({
                    branches: on
                      ? d.branches.filter((x) => x !== b.slug && !x.startsWith(`${b.slug}:`))
                      : [...d.branches, b.slug],
                  })
                }
              >
                {b.tr}
              </Chip>
            );
          })}
        </div>
        <div>
          <Button
            loading={busy}
            disabled={!draft || d.branches.length === 0 || d.display_name.trim().length < 2}
            onClick={() => void save()}
          >
            {t.trainer.save}
          </Button>
        </div>
      </Card>
      <GymPicker selected={p.gyms} onSaved={(out) => qc.setQueryData(["my-trainer-profile"], out)} />
    </Page>
  );
}

type Brief = { gym_id: string; name: string; district: string | null };

/** Gyms where the trainer teaches in person, searched in the OpenStreetMap-based list. */
function GymPicker({ selected, onSaved }: { selected: Brief[]; onSaved: (out: never) => void }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const found = useQuery({
    queryKey: ["gym-search", q],
    enabled: q.trim().length >= 2,
    queryFn: () => unwrap(api.GET("/api/v1/gyms", { params: { query: { q: q.trim(), limit: 20 } } })),
  });
  async function save(ids: string[]) {
    setError(null);
    try {
      onSaved((await unwrap(api.PUT("/api/v1/trainer/gyms", { body: { gym_ids: ids } }))) as never);
    } catch (err) {
      setError(errorText(err, t.states.errorBody));
    }
  }
  const ids = selected.map((g) => g.gym_id);
  return (
    <Card as="section" aria-labelledby="gyms-h">
      <h2 id="gyms-h" style={{ fontSize: 20 }}>
        {t.booking.myGyms}
      </h2>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {selected.map((g) => (
          <Chip key={g.gym_id} selected onClick={() => void save(ids.filter((x) => x !== g.gym_id))}>
            {g.name} ×
          </Chip>
        ))}
      </div>
      <Field
        label={t.booking.gymSearch}
        hint={t.booking.gymSearchHint}
        value={q}
        maxLength={80}
        onChange={(e) => setQ(e.target.value)}
      />
      {found.data && (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}
        >
          {found.data
            .filter((g) => !ids.includes(g.gym_id))
            .map((g) => (
              <li key={g.gym_id}>
                <Button
                  variant="ghost"
                  size="small"
                  disabled={ids.length >= 10}
                  onClick={() => void save([...ids, g.gym_id])}
                >
                  + {g.name}
                  {g.district ? ` · ${g.district}` : ""}
                </Button>
              </li>
            ))}
        </ul>
      )}
      {error && <div role="alert">{error}</div>}
      <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{t.booking.attribution}</span>
    </Card>
  );
}
