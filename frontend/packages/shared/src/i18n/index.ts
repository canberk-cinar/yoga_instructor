import { en } from "./en";
import { type Messages, tr } from "./tr";

export type Locale = "tr" | "en";
export type { Messages };

export const messages: Record<Locale, Messages> = { tr, en };
export const defaultLocale: Locale = "tr";

/** Fills {name} placeholders: fill(t.auth.verifyLead, { email }). */
export function fill(text: string, values: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (_, k: string) => String(values[k] ?? `{${k}}`));
}
