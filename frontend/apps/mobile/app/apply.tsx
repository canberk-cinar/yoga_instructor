/** MobileTrainerApplication: identity → expertise → profile → terms. */
import { unwrap } from "@forma/shared/api";
import { errorText, validNationalId } from "@forma/shared/domain";
import { fill } from "@forma/shared/i18n";
import { Redirect, useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { Field } from "../src/components/Field";
import { Checkbox, Notice, Segmented, Stepper } from "../src/components/Form";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { Card, Chip } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useAuth, useT } from "../src/lib/auth";
import { useCatalog } from "../src/lib/catalog";
import { type Local, pickDocument, pickImage, uploadDocument } from "../src/trainer/upload";

type Kind = "id_front" | "id_back" | "certificate";
type Place = "online" | "in_person" | "both";
interface Doc {
  document_id: string;
  kind: string;
  title: string;
}

function Apply() {
  const t = useT();
  const router = useRouter();
  const { me, reload } = useAuth();
  const catalog = useCatalog();
  const [i, setI] = useState(0);
  const [legalName, setLegalName] = useState(me?.user.display_name ?? "");
  const [nationalId, setNationalId] = useState("");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [fields, setFields] = useState<string[]>([]);
  const [years, setYears] = useState(3);
  const [certTitle, setCertTitle] = useState("");
  const [bio, setBio] = useState("");
  const [city, setCity] = useState("");
  const [place, setPlace] = useState<Place>("online");
  const [agree, setAgree] = useState({ terms: false, data: false, conduct: false });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  if (sent)
    return (
      <Page title={t.mobile.applyDone}>
        <Card>
          <Text variant="h2">{t.trainer.pendingTitle}</Text>
          <Text tone="body">{t.trainer.pendingBody}</Text>
        </Card>
        <Button label={t.mobile.goMemberHome} onPress={() => router.replace("/")} />
      </Page>
    );
  const status = me?.trainer.status;
  if (status === "pending" || status === "approved") return <Redirect href="/profile" />;

  const steps = [
    [t.trainer.step1Title, t.trainer.step1Lead],
    [t.trainer.step2Title, t.trainer.step2Lead],
    [t.trainer.step3Title, t.trainer.step3Lead],
    [t.trainer.step4Title, t.trainer.step4Lead],
  ] as const;
  const [title, lead] = steps[i]!;
  const doc = (k: Kind) => docs.find((d) => d.kind === k);
  const certs = docs.filter((d) => d.kind === "certificate");
  const canNext = [
    legalName.trim().length >= 3 && validNationalId(nationalId) && !!doc("id_front") && !!doc("id_back"),
    fields.length > 0 && certs.length > 0,
    bio.trim().length >= 20,
    agree.terms && agree.data && agree.conduct,
  ][i];

  const remove = async (d: Doc) => {
    await api.DELETE("/api/v1/trainer/application/documents/{document_id}", {
      params: { path: { document_id: d.document_id } },
    });
    setDocs((all) => all.filter((x) => x.document_id !== d.document_id));
  };

  const add = async (kind: Kind, label: string, pick: () => Promise<Local | "denied" | null>) => {
    setError(null);
    const file = await pick();
    if (file === "denied") return setError(t.mobile.cameraDenied);
    if (!file) return;
    setBusy(kind);
    try {
      const name = kind === "certificate" ? certTitle.trim() || file.name : label;
      const added = await uploadDocument(file, kind, name);
      const old = kind === "certificate" ? undefined : doc(kind);
      if (old) await remove(old);
      setDocs((all) => [...all, added]);
      setCertTitle("");
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };

  const submit = async () => {
    setBusy("submit");
    setError(null);
    try {
      await unwrap(
        api.POST("/api/v1/trainer/application", {
          body: {
            legal_name: legalName.trim(),
            national_id: nationalId,
            branches: fields,
            experience_years: years,
            bio: bio.trim(),
            place,
            city: city.trim() || null,
            document_ids: docs.map((d) => d.document_id),
            accept_terms: true,
            accept_data: true,
            accept_conduct: true,
          },
        }),
      );
      setSent(true);
      await reload();
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(null);
    }
  };

  /** One upload box: an identity side (camera or gallery) or a certificate (any file). */
  const slot = (kind: Kind, label: string) => {
    const has = kind === "certificate" ? undefined : doc(kind);
    return (
      <Card>
        <Text variant="bodyStrong">{label}</Text>
        <Text variant="label" tone="secondary">
          {has ? t.trainer.uploaded : t.trainer.certHint}
        </Text>
        <View style={styles.row}>
          {kind === "certificate" ? (
            <Button
              label={t.mobile.pickFile}
              variant="secondary"
              loading={busy === kind}
              disabled={busy !== null}
              accessibilityHint={label}
              onPress={() => void add(kind, label, pickDocument)}
              style={styles.fill}
            />
          ) : (
            (["camera", "library"] as const).map((source) => {
              const text = source === "camera" ? t.mobile.camera : t.mobile.gallery;
              return (
                <Button
                  key={source}
                  label={`${text}: ${label}`}
                  variant="secondary"
                  loading={busy === kind}
                  disabled={busy !== null}
                  onPress={() => void add(kind, label, () => pickImage(source))}
                  style={styles.fill}
                />
              );
            })
          )}
        </View>
      </Card>
    );
  };

  return (
    <Page title={t.mobile.apply}>
      <Text variant="label" tone="brand">
        {fill(t.trainer.stepOf, { n: i + 1, total: steps.length })}
      </Text>
      <Text variant="title">{title}</Text>
      <Text tone="secondary">{lead}</Text>

      {i === 0 ? (
        <>
          <Field
            label={t.trainer.legalName}
            value={legalName}
            onChangeText={setLegalName}
            maxLength={120}
            autoComplete="name"
          />
          <Field
            label={t.trainer.nationalId}
            value={nationalId}
            onChangeText={(v) => setNationalId(v.replace(/\D/g, ""))}
            keyboardType="number-pad"
            maxLength={11}
            autoComplete="off"
            error={
              nationalId.length === 11 && !validNationalId(nationalId) ? t.trainer.nationalIdInvalid : null
            }
          />
          {slot("id_front", t.trainer.idFront)}
          {slot("id_back", t.trainer.idBack)}
          <Text variant="small" tone="secondary">
            {t.trainer.idNote}
          </Text>
        </>
      ) : null}

      {i === 1 ? (
        <>
          <Text variant="bodyStrong">{fill(t.trainer.fields, { n: fields.length })}</Text>
          <View style={styles.chips}>
            {catalog.data?.branches.map((b) => (
              <Chip
                key={b.slug}
                label={b.tr}
                selected={fields.includes(b.slug)}
                onPress={() =>
                  setFields((f) =>
                    f.includes(b.slug) ? f.filter((x) => x !== b.slug) : f.length < 12 ? [...f, b.slug] : f,
                  )
                }
              />
            ))}
          </View>
          <Text variant="bodyStrong">{t.trainer.years}</Text>
          <Stepper label={t.trainer.years} value={years} min={0} max={60} onChange={setYears} />
          <Text variant="bodyStrong">{t.trainer.certs}</Text>
          {!certs.length ? <Text tone="secondary">{t.trainer.certsEmpty}</Text> : null}
          {certs.map((c) => (
            <View key={c.document_id} style={styles.cert}>
              <Text style={styles.fill}>{c.title}</Text>
              <Button
                label={t.trainer.remove}
                variant="ghost"
                accessibilityHint={c.title}
                onPress={() => void remove(c)}
              />
            </View>
          ))}
          <Field label={t.trainer.certTitle} value={certTitle} onChangeText={setCertTitle} maxLength={120} />
          {slot("certificate", t.trainer.addCert)}
        </>
      ) : null}

      {i === 2 ? (
        <>
          <Field
            label={fill(t.trainer.bio, { n: bio.length })}
            hint={t.trainer.bioHint}
            value={bio}
            onChangeText={setBio}
            maxLength={400}
            multiline
          />
          <Field label={t.trainer.city} value={city} onChangeText={setCity} maxLength={60} />
          <Text variant="bodyStrong">{t.trainer.place}</Text>
          <Segmented
            label={t.trainer.place}
            value={place}
            onChange={setPlace}
            options={[
              ["online", t.trainer.place_online],
              ["in_person", t.trainer.place_in_person],
              ["both", t.trainer.place_both],
            ]}
          />
        </>
      ) : null}

      {i === 3 ? (
        <>
          <Card>
            <Text variant="bodyStrong">{t.trainer.termsTitle}</Text>
            {[t.trainer.terms1, t.trainer.terms2, t.trainer.terms3].map((line) => (
              <Text key={line} variant="label" tone="body">
                {line}
              </Text>
            ))}
          </Card>
          <Checkbox checked={agree.terms} onChange={(v) => setAgree((a) => ({ ...a, terms: v }))}>
            {t.trainer.acceptTerms}
          </Checkbox>
          <Checkbox checked={agree.data} onChange={(v) => setAgree((a) => ({ ...a, data: v }))}>
            {t.trainer.acceptData}
          </Checkbox>
          <Checkbox checked={agree.conduct} onChange={(v) => setAgree((a) => ({ ...a, conduct: v }))}>
            {t.trainer.acceptConduct}
          </Checkbox>
        </>
      ) : null}

      {error ? <Notice>{error}</Notice> : null}
      {i < steps.length - 1 ? (
        <Button label={t.trainer.next} disabled={!canNext || busy !== null} onPress={() => setI(i + 1)} />
      ) : (
        <Button
          label={t.trainer.submit}
          disabled={!canNext}
          loading={busy === "submit"}
          onPress={() => void submit()}
        />
      )}
      {i > 0 ? <Button label={t.trainer.back} variant="ghost" onPress={() => setI(i - 1)} /> : null}
    </Page>
  );
}

export default function ApplyScreen() {
  return (
    <RequireAccount>
      <Apply />
    </RequireAccount>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  row: { gap: 8 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  cert: { flexDirection: "row", alignItems: "center", gap: 8 },
});
