import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link, type LinkProps } from "react-router";

import { cx } from "../../lib/cx";
import s from "./Button.module.css";

export type ButtonVariant = "primary" | "secondary" | "onHero" | "ghost";

interface Common {
  variant?: ButtonVariant;
  size?: "default" | "small";
  block?: boolean;
}

function classes({ variant = "primary", size = "default", block }: Common, extra?: string) {
  return cx(s.button, s[variant], size === "small" && s.small, block && s.block, extra);
}

export function Button({
  variant,
  size,
  block,
  loading = false,
  className,
  children,
  disabled,
  type = "button",
  ...rest
}: Common & ButtonHTMLAttributes<HTMLButtonElement> & { loading?: boolean; children: ReactNode }) {
  return (
    <button
      type={type}
      className={classes({ variant, size, block }, className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <span className={s.spinner} aria-hidden="true" />}
      {children}
    </button>
  );
}

export function ButtonLink({ variant, size, block, className, ...rest }: Common & LinkProps) {
  return <Link className={classes({ variant, size, block }, className)} {...rest} />;
}
