import type { CategoryName, CoachSlug } from "@forma/shared/tokens";
import type { CSSProperties, HTMLAttributes, ReactNode } from "react";

import { cx } from "../../lib/cx";
import s from "./Card.module.css";

interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: "article" | "section" | "div";
  /** Colour-coded info card: the category's (or coach's) background and text colour. */
  category?: CategoryName;
  coach?: CoachSlug;
  inner?: boolean;
  children: ReactNode;
}

export function Card({
  as: Tag = "section",
  category,
  coach,
  inner,
  className,
  style,
  children,
  ...rest
}: CardProps) {
  const tone: CSSProperties | undefined = category
    ? {
        background: `var(--cat-${category}-bg)`,
        color: `var(--cat-${category}-text)`,
        borderColor: "transparent",
      }
    : coach
      ? { background: `var(--coach-${coach}-bg)`, borderColor: `var(--coach-${coach}-line)` }
      : undefined;
  return (
    <Tag className={cx(s.card, inner && s.inner, className)} style={{ ...tone, ...style }} {...rest}>
      {children}
    </Tag>
  );
}
