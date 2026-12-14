import { useLocale } from "./auth";

/** A calendar day in the phone's time zone (toISOString would give the UTC day). */
export function localDay(d = new Date()): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

/** Numbers and short dates in the account's language. */
export function useFormat() {
  const locale = useLocale();
  return {
    num: (n: number, digits = 1) => n.toLocaleString(locale, { maximumFractionDigits: digits }),
    /** "+1,5" / "−3": the sign is always shown. */
    signed: (n: number, digits = 1) =>
      `${n < 0 ? "−" : "+"}${Math.abs(n).toLocaleString(locale, { maximumFractionDigits: digits })}`,
    // A date-only string is read as noon, so no time zone moves it to the day before.
    day: (iso: string) =>
      new Date(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString(locale, {
        day: "numeric",
        month: "short",
      }),
    locale,
  };
}
