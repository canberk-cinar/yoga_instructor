import type { Catalog } from "@forma/shared/domain";
import { useQuery } from "@tanstack/react-query";

import { api } from "./api";

/** GET /api/v1/catalog: static per release, cached for the session. */
export function useCatalog() {
  return useQuery({
    queryKey: ["catalog"],
    staleTime: Infinity,
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/catalog");
      if (!response.ok || !data) throw new Error(`catalog: HTTP ${response.status}`);
      return data as unknown as Catalog;
    },
  });
}
