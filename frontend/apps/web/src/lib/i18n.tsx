import { defaultLocale, type Locale, type Messages, messages } from "@forma/shared/i18n";
import { createContext, type ReactNode, useContext } from "react";

const I18nContext = createContext<Messages>(messages[defaultLocale]);

export function I18nProvider({ locale = defaultLocale, children }: { locale?: Locale; children: ReactNode }) {
  return <I18nContext.Provider value={messages[locale]}>{children}</I18nContext.Provider>;
}

/** The current language's copy: `const t = useT(); t.nav.today`. */
export function useT(): Messages {
  return useContext(I18nContext);
}
