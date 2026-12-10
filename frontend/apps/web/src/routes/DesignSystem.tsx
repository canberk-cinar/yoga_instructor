import { category, type CategoryName, color, contrast, typeScale } from "@forma/shared/tokens";
import { useState } from "react";

import { Button } from "../components/Button/Button";
import { Card } from "../components/Card/Card";
import { Chip, Tag } from "../components/Chip/Chip";
import { CoachMark } from "../components/CoachMark/CoachMark";
import { Field } from "../components/Field/Field";
import { Hero } from "../components/Hero/Hero";
import { Page } from "../components/Page/Page";
import {
  DeniedState,
  EmptyState,
  ErrorState,
  LoadingState,
  OfflineBanner,
} from "../components/StateScreen/StateScreen";
import { useToast } from "../components/Toast/Toast";

const SWATCHES: Array<[keyof typeof color, string]> = [
  ["page", "Zemin"],
  ["card", "Kart"],
  ["line", "Çizgi"],
  ["lineInput", "Girdi çizgisi"],
  ["text", "Metin"],
  ["textSecondary", "Metin ikincil"],
  ["brandDark", "Marka koyu"],
  ["brand", "Marka yeşil"],
  ["brandLight", "Marka açık"],
  ["lime", "Limon"],
  ["warningBg", "Uyarı zemini"],
  ["negativeBg", "Nötr olumsuz"],
];

/** Living style guide (design: WebDesignSystem), rendered from the real components and tokens. */
export function DesignSystem() {
  const toast = useToast();
  const [chip, setChip] = useState("Kuvvet");
  const [theme, setTheme] = useState<"light" | "dark" | "system">("system");

  const applyTheme = (next: typeof theme) => {
    setTheme(next);
    if (next === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", next);
  };

  return (
    <Page
      title="Tasarım sistemi"
      heading={
        <Hero
          title="Tasarım sistemi"
          lead="Tüm ekranlarda kullanılan renk, yazı ve bileşenler. Kırmızı hiçbir yerde kullanılmaz: uyarı turuncu, olumsuz durum kahverengidir."
        >
          <Button variant="onHero" onClick={() => toast("Limon buton: hero üstündeki tek ana eylem")}>
            Hero üstü buton
          </Button>
        </Hero>
      }
    >
      <section
        aria-labelledby="theme"
        style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}
      >
        <h2 id="theme" style={{ fontSize: 20, marginRight: 8 }}>
          Tema
        </h2>
        {(["system", "light", "dark"] as const).map((k) => (
          <Chip key={k} selected={theme === k} onClick={() => applyTheme(k)}>
            {{ system: "Sistem", light: "Açık", dark: "Koyu" }[k]}
          </Chip>
        ))}
      </section>

      <Card>
        <h2 style={{ fontSize: 20 }}>Renkler</h2>
        <div
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: 12 }}
        >
          {SWATCHES.map(([name, label]) => (
            <div key={name} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <span
                style={{
                  height: 56,
                  borderRadius: 12,
                  border: "1px solid var(--color-line)",
                  background: `var(--color-${name.replace(/[A-Z]/g, (m) => `-${m.toLowerCase()}`)})`,
                }}
              />
              <span style={{ fontSize: 13, fontWeight: 600 }}>{label}</span>
              <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }}>{color[name][0]}</span>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h2 style={{ fontSize: 20 }}>Dal ve anlam renkleri</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {(Object.keys(category) as CategoryName[]).map((k) => (
            <Tag key={k} category={k}>
              {category[k].label}
            </Tag>
          ))}
          <Tag tone="warning">Uyarı</Tag>
          <Tag tone="negative">İptal edildi</Tag>
        </div>
        <p style={{ margin: 0, fontSize: 13, color: "var(--color-text-secondary)" }}>
          Metin / zemin kontrastı (açık tema), en düşük:{" "}
          {Math.min(...Object.values(category).map((c) => contrast(c.text[0], c.bg[0]))).toFixed(2)}:1
        </p>
      </Card>

      <Card>
        <h2 style={{ fontSize: 20 }}>Yazı</h2>
        {Object.entries(typeScale).map(([k, [size, weight]]) => (
          <span
            key={k}
            style={{
              fontSize: Math.min(size, 56),
              fontWeight: weight,
              letterSpacing: "-0.02em",
              lineHeight: 1.15,
            }}
          >
            {k} · {size}/{weight} Antrenmanın sana göre
          </span>
        ))}
      </Card>

      <Card>
        <h2 style={{ fontSize: 20 }}>Buton, çip, alan</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <Button>Ana buton</Button>
          <Button variant="secondary">İkincil</Button>
          <Button variant="ghost">Sade</Button>
          <Button disabled>Pasif</Button>
          <Button loading>Kaydediliyor</Button>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {["Kuvvet", "Yoga", "Koşu"].map((k) => (
            <Chip key={k} selected={chip === k} onClick={() => setChip(k)}>
              {k}
            </Chip>
          ))}
        </div>
        <div
          style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: 16 }}
        >
          <Field label="E-posta" type="email" placeholder="ornek@eposta.com" hint="Giriş için kullanılır" />
          <Field label="Şifre" type="password" error="En az 10 karakter olmalı" />
        </div>
      </Card>

      <Card>
        <h2 style={{ fontSize: 20 }}>Koçlar</h2>
        <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}>
          {(["atlas", "lina", "tempo", "nova"] as const).map((k) => (
            <CoachMark key={k} who={k} size={56} />
          ))}
          <CoachMark who="human" initials="EK" size={56} label="Elif K." />
        </div>
      </Card>

      <section
        style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}
      >
        <LoadingState label="Programın hazırlanıyor…" />
        <ErrorState onRetry={() => toast("Yeniden deneniyor")} code="P-503" />
        <EmptyState
          title="Henüz randevun yok"
          body="Bir hoca seç ve ilk dersini ayırt."
          action={<Button>Hoca bul</Button>}
        />
        <DeniedState />
      </section>
      <OfflineBanner onReconnect={() => toast("Bağlandı")} />
    </Page>
  );
}
