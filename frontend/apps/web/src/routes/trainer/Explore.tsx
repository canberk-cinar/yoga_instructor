import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { Card } from "../../components/Card/Card";
import { Chip } from "../../components/Chip/Chip";
import { Hero } from "../../components/Hero/Hero";
import { Page } from "../../components/Page/Page";
import { EmptyState, ErrorState, LoadingState } from "../../components/StateScreen/StateScreen";
import { api } from "../../lib/api";
import { useCatalog } from "../../lib/catalog";
import { useT } from "../../lib/i18n";
import { branchLabel } from "../../lib/trainers";
import { TrainerPhoto } from "./TrainerPhoto";

/** Explore (W6a part): published trainers by field. The map and gyms arrive with W6b. */
export function Explore() {
  const t = useT();
  const catalog = useCatalog();
  const [branch, setBranch] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["trainers", branch],
    queryFn: () => unwrap(api.GET("/api/v1/trainers", { params: { query: branch ? { branch } : {} } })),
  });
  return (
    <Page
      title={t.trainer.listTitle}
      heading={<Hero title={t.trainer.listTitle} lead={t.trainer.listLead} />}
    >
      <div
        style={{ display: "flex", flexWrap: "wrap", gap: 8 }}
        role="group"
        aria-label={t.trainer.listTitle}
      >
        <Chip selected={branch === null} onClick={() => setBranch(null)}>
          {t.trainer.allBranches}
        </Chip>
        {catalog.data?.branches.map((b) => (
          <Chip key={b.slug} selected={branch === b.slug} onClick={() => setBranch(b.slug)}>
            {b.tr}
          </Chip>
        ))}
      </div>
      {list.isPending ? (
        <LoadingState />
      ) : list.isError ? (
        <ErrorState onRetry={() => void list.refetch()} />
      ) : list.data.length === 0 ? (
        <EmptyState title={t.trainer.listEmpty} />
      ) : (
        <ul
          style={{
            margin: 0,
            padding: 0,
            listStyle: "none",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
            gap: 16,
          }}
        >
          {list.data.map((p) => (
            <li key={p.user_id}>
              <Card as="article" style={{ height: "100%" }}>
                <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
                  <TrainerPhoto id={p.user_id} name={p.display_name} hasPhoto={p.has_photo} size={56} />
                  <div style={{ display: "flex", flexDirection: "column" }}>
                    <Link
                      to={`/trainers/${p.user_id}`}
                      style={{ fontWeight: 600, fontSize: 17, color: "inherit" }}
                    >
                      {p.display_name}
                    </Link>
                    <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                      {fill(t.trainer.experience, { n: p.experience_years })}
                      {p.city ? ` · ${p.city}` : ""}
                    </span>
                  </div>
                </div>
                {p.headline && <span style={{ fontSize: 14 }}>{p.headline}</span>}
                <span style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>
                  {p.branches.map((b) => branchLabel(catalog.data, b)).join(" · ")}
                </span>
              </Card>
            </li>
          ))}
        </ul>
      )}
      <p style={{ margin: 0, fontSize: 13, color: "var(--color-text-secondary)" }}>{t.trainer.mapSoon}</p>
    </Page>
  );
}
