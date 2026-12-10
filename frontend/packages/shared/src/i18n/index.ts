import { en } from "./en";
import { type Messages, tr } from "./tr";

export type Locale = "tr" | "en";
export type { Messages };

export const messages: Record<Locale, Messages> = { tr, en };
export const defaultLocale: Locale = "tr";
