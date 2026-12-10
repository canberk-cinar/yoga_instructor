import type { CategoryName } from "@forma/shared/tokens";
import type { ButtonHTMLAttributes, CSSProperties, ReactNode } from "react";

import s from "./Chip.module.css";

/** A toggle chip (filters, multi-select answers). */
export function Chip({
  selected = false,
  children,
  ...rest
}: { selected?: boolean; children: ReactNode } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" className={s.chip} aria-pressed={selected} {...rest}>
      {children}
    </button>
  );
}

/** A static label; with `category` it carries that category's colours. */
export function Tag({
  category,
  tone,
  children,
}: {
  category?: CategoryName;
  tone?: "warning" | "negative" | "brand";
  children: ReactNode;
}) {
  const style: CSSProperties | undefined = category
    ? { background: `var(--cat-${category}-bg)`, color: `var(--cat-${category}-text)` }
    : tone === "warning"
      ? { background: "var(--color-warning-bg)", color: "var(--color-warning-text)" }
      : tone === "negative"
        ? { background: "var(--color-negative-bg)", color: "var(--color-negative-text)" }
        : tone === "brand"
          ? { background: "var(--color-brand-light)", color: "var(--color-brand-on-light)" }
          : undefined;
  return (
    <span className={s.tag} style={style}>
      {children}
    </span>
  );
}
