import { passwordStrength } from "@forma/shared/domain";
import { type InputHTMLAttributes, type ReactNode, useState } from "react";

import { useT } from "../../lib/i18n";
import { Field } from "../Field/Field";
import s from "./Form.module.css";

/** An on/off switch (role="switch"); `label` names it for screen readers. */
export function Switch({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className={s.switch}
      disabled={disabled}
      onClick={() => onChange(!checked)}
    >
      <span className={s.knob} aria-hidden="true" />
    </button>
  );
}

export function Checkbox({
  checked,
  onChange,
  children,
  required,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  children: ReactNode;
  required?: boolean;
}) {
  const t = useT();
  return (
    <label className={s.check}>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        required={required}
      />
      <span>
        {children}
        {required && <span className={s.req}> ({t.auth.required})</span>}
      </span>
    </label>
  );
}

/** A selectable card with a title and a hint (goals, levels, places). */
export function Choice({
  selected,
  title,
  hint,
  onClick,
  disabled,
}: {
  selected: boolean;
  title: string;
  hint?: string;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button type="button" className={s.choice} aria-pressed={selected} onClick={onClick} disabled={disabled}>
      <span className={s.choiceTitle}>{title}</span>
      {hint && <span className={s.choiceHint}>{hint}</span>}
    </button>
  );
}

export function Stepper({
  value,
  min,
  max,
  step = 1,
  onChange,
  label,
}: {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
  label: string;
}) {
  const t = useT();
  return (
    <div role="group" aria-label={label} className={s.stepper}>
      <button
        type="button"
        aria-label={`${label}: ${t.onboarding.decrease}`}
        disabled={value <= min}
        onClick={() => onChange(Math.max(min, value - step))}
      >
        −
      </button>
      <output aria-live="polite">{value}</output>
      <button
        type="button"
        aria-label={`${label}: ${t.onboarding.increase}`}
        disabled={value >= max}
        onClick={() => onChange(Math.min(max, value + step))}
      >
        +
      </button>
    </div>
  );
}

const STRENGTH_COLORS = [
  "var(--color-line)",
  "var(--cat-strength-accent)",
  "#C99A00",
  "var(--cat-health-accent)",
  "var(--color-brand)",
];

/** Password field with show / hide and, when `meter`, the design's 4-bar strength meter. */
export function PasswordField({
  meter = false,
  label,
  error,
  ...rest
}: { meter?: boolean; label: string; error?: string | null } & InputHTMLAttributes<HTMLInputElement>) {
  const t = useT();
  const [shown, setShown] = useState(false);
  const value = String(rest.value ?? "");
  const strength = passwordStrength(value);
  const levels = t.auth.strengthLevels.split("|");
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div style={{ position: "relative" }}>
        <Field label={label} type={shown ? "text" : "password"} error={error} {...rest} />
        <button
          type="button"
          className={s.reveal}
          onClick={() => setShown(!shown)}
          aria-pressed={shown}
          style={error ? { bottom: 30 } : undefined}
        >
          {shown ? t.auth.hide : t.auth.show}
        </button>
      </div>
      {meter && (
        <>
          <div className={s.bars} aria-hidden="true">
            {[1, 2, 3, 4].map((i) => (
              <span
                key={i}
                className={s.bar}
                style={{ background: i <= strength ? STRENGTH_COLORS[strength] : undefined }}
              />
            ))}
          </div>
          <span style={{ fontSize: 12, color: "var(--color-text-secondary)" }} aria-live="polite">
            {strength === 0 ? t.auth.strengthHint : `${t.auth.strength}: ${levels[strength - 1]}`}
          </span>
        </>
      )}
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: Array<[T, string]>;
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className={s.segmented}>
      {options.map(([k, text]) => (
        <button key={k} type="button" aria-pressed={value === k} onClick={() => onChange(k)}>
          {text}
        </button>
      ))}
    </div>
  );
}
