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

/** Turkish dative of a name with its apostrophe, by vowel harmony: Lina'ya, Atlas'a, Tempo'ya, Elif'e. */
export function dativeTr(name: string): string {
  const lower = name.toLocaleLowerCase("tr");
  const vowels = [...lower].filter((c) => "aeıioöuü".includes(c));
  const last = vowels.at(-1) ?? "a";
  const back = "aıou".includes(last);
  const endsWithVowel = "aeıioöuü".includes(lower.at(-1) ?? "");
  return `${name}'${endsWithVowel ? "y" : ""}${back ? "a" : "e"}`;
}
