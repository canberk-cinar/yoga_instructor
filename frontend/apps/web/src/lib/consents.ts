import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";

import { api } from "./api";

export type ConsentScope = "health_data" | "cross_border_llm";

/** Current consent texts (public). The grant must quote the version and hash of the text shown. */
export function useConsentTexts(lang = "tr") {
  return useQuery({
    queryKey: ["consent-texts"],
    queryFn: () => unwrap(api.GET("/api/v1/consent-texts")),
    staleTime: 3_600_000,
    select: (texts) => Object.fromEntries(texts.filter((x) => x.lang === lang).map((x) => [x.scope, x])),
  });
}

export async function grantConsent(text: { scope: string; version: string; sha256: string }) {
  return unwrap(
    api.POST("/api/v1/me/consents", {
      body: { scope: text.scope, text_version: text.version, text_sha256: text.sha256 },
    }),
  );
}
