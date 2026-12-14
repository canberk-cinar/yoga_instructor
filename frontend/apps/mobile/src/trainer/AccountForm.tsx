/** The payout account. IBAN and identity number stay in this form's memory and go to our API only. */
import { unwrap } from "@forma/shared/api";
import { errorText, validIban } from "@forma/shared/domain";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Checkbox, Notice } from "../components/Form";
import { Card, Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";

type Kind = "personal" | "private_company" | "limited_company";
const KINDS: Kind[] = ["personal", "private_company", "limited_company"];

export function AccountForm({ onDone }: { onDone: () => void }) {
  const t = useT();
  const qc = useQueryClient();
  const [f, setF] = useState({
    kind: "personal" as Kind,
    legal_name: "",
    iban: "",
    identity: "",
    tax_office: "",
    tax_number: "",
    address: "",
    city: "",
    agree: false,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const digits = (v: string) => v.replace(/\D/g, "");
  const ok =
    f.agree &&
    f.legal_name.trim().length >= 3 &&
    validIban(f.iban) &&
    f.address.trim().length >= 5 &&
    f.city.trim().length >= 2 &&
    (f.kind === "limited_company" || f.identity.length === 11) &&
    (f.kind === "personal" || !!f.tax_office.trim()) &&
    (f.kind !== "limited_company" || f.tax_number.length === 10);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await unwrap(
        api.PUT("/api/v1/trainer/payout-account", {
          body: {
            kind: f.kind,
            legal_name: f.legal_name.trim(),
            iban: f.iban.replace(/\s/g, "").toUpperCase(),
            identity_number: f.kind === "limited_company" ? null : f.identity,
            tax_office: f.kind === "personal" ? null : f.tax_office.trim(),
            tax_number: f.kind === "limited_company" ? f.tax_number : null,
            address: f.address.trim(),
            city: f.city.trim(),
            accept_terms: true,
          },
        }),
      );
      await qc.invalidateQueries({ queryKey: ["earnings"] });
      onDone();
    } catch (e) {
      setError(errorText(e, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <Text variant="h3">{t.income.account}</Text>
      <Notice>{t.income.accountMissing}</Notice>
      <Text variant="bodyStrong">{t.income.kind}</Text>
      <View style={styles.chips}>
        {KINDS.map((k) => (
          <Chip
            key={k}
            label={t.income[`kind_${k}`]}
            selected={f.kind === k}
            onPress={() => set({ kind: k })}
          />
        ))}
      </View>
      <Field
        label={t.income.legalName}
        value={f.legal_name}
        onChangeText={(v) => set({ legal_name: v })}
        maxLength={160}
      />
      <Field
        label={t.income.iban}
        value={f.iban}
        onChangeText={(v) => set({ iban: v.toUpperCase() })}
        error={
          f.iban.replace(/\s/g, "").length >= 26 && !validIban(f.iban) ? t.income.ibanInvalid : undefined
        }
        autoCapitalize="characters"
        autoCorrect={false}
        autoComplete="off"
        maxLength={34}
      />
      {f.kind !== "limited_company" ? (
        <Field
          label={t.income.identity}
          value={f.identity}
          onChangeText={(v) => set({ identity: digits(v) })}
          keyboardType="number-pad"
          autoComplete="off"
          maxLength={11}
        />
      ) : null}
      {f.kind !== "personal" ? (
        <Field
          label={t.income.taxOffice}
          value={f.tax_office}
          onChangeText={(v) => set({ tax_office: v })}
          maxLength={80}
        />
      ) : null}
      {f.kind === "limited_company" ? (
        <Field
          label={t.income.taxNumber}
          value={f.tax_number}
          onChangeText={(v) => set({ tax_number: digits(v) })}
          keyboardType="number-pad"
          maxLength={10}
        />
      ) : null}
      <Field
        label={t.income.address}
        value={f.address}
        onChangeText={(v) => set({ address: v })}
        maxLength={240}
      />
      <Field label={t.income.city} value={f.city} onChangeText={(v) => set({ city: v })} maxLength={60} />
      <Checkbox checked={f.agree} onChange={(v) => set({ agree: v })}>
        {t.income.acceptTerms}
      </Checkbox>
      <Text variant="small" tone="secondary">
        {t.income.secureNote}
      </Text>
      {error ? <Notice>{error}</Notice> : null}
      <Button label={t.income.save} disabled={!ok} loading={busy} onPress={() => void save()} />
    </Card>
  );
}

const styles = StyleSheet.create({ chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 } });
