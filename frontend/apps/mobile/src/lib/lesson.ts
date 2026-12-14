/** Lesson times are Istanbul wall time, wherever the phone is. */
import { useLocale } from "./auth";

const timeZone = "Europe/Istanbul";

/** "2026-12-16" for an instant, as the day it falls on in Istanbul. */
export const dayKey = (iso: string) => new Date(iso).toLocaleDateString("sv-SE", { timeZone });

export function useLessonTime() {
  const locale = useLocale();
  const on = (key: string, options: Intl.DateTimeFormatOptions) =>
    new Date(`${key}T12:00:00Z`).toLocaleDateString(locale, { ...options, timeZone });
  return {
    hhmm: (iso: string) =>
      new Date(iso).toLocaleTimeString(locale, { timeZone, hour: "2-digit", minute: "2-digit" }),
    when: (iso: string) =>
      new Date(iso).toLocaleString(locale, {
        timeZone,
        day: "numeric",
        month: "long",
        weekday: "short",
        hour: "2-digit",
        minute: "2-digit",
      }),
    weekday: (key: string) => on(key, { weekday: "short" }),
    dayOfMonth: (key: string) => on(key, { day: "numeric" }),
    longDay: (key: string) => on(key, { day: "numeric", month: "long", weekday: "long" }),
  };
}
