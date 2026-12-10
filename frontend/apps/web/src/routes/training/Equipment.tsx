import { unwrap } from "@forma/shared/api";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "../../components/Button/Button";
import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Hero } from "../../components/Hero/Hero";
import { LockedFeature, useFeature } from "../../components/Locked/LockedFeature";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { useToast } from "../../components/Toast/Toast";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { errorText } from "../auth/AuthLayout";

/** Design: WebEquipment (EquipmentPicker): equipment per sport, then the program is rewritten. */
export function Equipment() {
  const t = useT();
  const toast = useToast();
  const qc = useQueryClient();
  const auth = useAuth();
  const catalog = useCatalog();
  const [sel, setSel] = useState<Record<string, string | null>>(() => ({
    ...(auth.me?.profile.equipment ?? {}),
  }));
  const [busy, setBusy] = useState(false);
  const allowed = useFeature("equipment_program");

  if (!allowed)
    return (
      <Page title={t.premium.lockedEquipTitle} heading={null}>
        <LockedFeature
          title={t.premium.lockedEquipTitle}
          body={t.premium.lockedEquipBody}
          perks={t.premium.lockedEquipPerks.split("|")}
          back="/program"
        />
      </Page>
    );
  if (catalog.isPending)
    return (
      <Page title={t.training.equipTitle}>
        <LoadingState />
      </Page>
    );
  if (catalog.isError)
    return (
      <Page title={t.training.equipTitle}>
        <ErrorState onRetry={() => void catalog.refetch()} />
      </Page>
    );
  const c = catalog.data;
  const sports = auth.me?.profile.sports ?? [];

  async function save() {
    setBusy(true);
    try {
      auth.setMe(await unwrap(api.PATCH("/api/v1/me/profile", { body: { equipment: sel } })));
      qc.setQueryData(["program"], await unwrap(api.POST("/api/v1/program", {})));
      await qc.invalidateQueries({ queryKey: ["today"] });
      toast(t.training.equipSaved);
    } catch (err) {
      toast(errorText(err, t.states.errorBody));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page
      title={t.training.equipTitle}
      heading={<Hero title={t.training.equipTitle} lead={t.training.equipLead} />}
    >
      {!sports.length ? (
        <EmptyState title={t.training.equipTitle} body={t.training.noSports} />
      ) : (
        sports.map((sp) => (
          <Card key={sp} as="section" aria-label={c.sports[sp]?.tr}>
            <h2 style={{ fontSize: 20 }}>{c.sports[sp]?.tr}</h2>
            {(c.sports[sp]?.groups ?? []).map((g) => (
              <div key={g.tr} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <span style={{ fontSize: 14, fontWeight: 600, color: "var(--color-text-secondary)" }}>
                  {g.tr}
                </span>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {g.items.map((item) => {
                    const spec = c.equipment[item];
                    const on = item in sel;
                    return (
                      <span key={item} style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                        <Chip
                          selected={on}
                          title={spec?.hint || undefined}
                          onClick={() => {
                            const next = { ...sel };
                            if (on) delete next[item];
                            else next[item] = null;
                            setSel(next);
                          }}
                        >
                          {spec?.tr ?? item}
                        </Chip>
                        {on && spec?.details && (
                          <select
                            aria-label={spec.tr}
                            value={sel[item] ?? ""}
                            onChange={(e) => setSel({ ...sel, [item]: e.target.value || null })}
                            style={{
                              minHeight: 40,
                              borderRadius: 10,
                              border: "1px solid var(--color-line-input)",
                              background: "var(--color-card)",
                              color: "var(--color-text)",
                              padding: "0 8px",
                            }}
                          >
                            <option value="">—</option>
                            {spec.details.map((d) => (
                              <option key={d} value={d}>
                                {d}
                              </option>
                            ))}
                          </select>
                        )}
                      </span>
                    );
                  })}
                </div>
              </div>
            ))}
          </Card>
        ))
      )}
      <Button onClick={() => void save()} loading={busy} style={{ alignSelf: "flex-start" }}>
        {t.training.saveEquipment}
      </Button>
    </Page>
  );
}
