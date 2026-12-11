import { useQuery } from "@tanstack/react-query";

import { api } from "./api";

/** The active program; `null` when none was written yet (404). */
export const useProgram = () =>
  useQuery({
    queryKey: ["program"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/program");
      if (response.status === 404) return null;
      if (!response.ok || !data) throw new Error(`program: HTTP ${response.status}`);
      return data;
    },
  });

export const coachName = (slug: string | null | undefined) =>
  slug ? slug[0]!.toUpperCase() + slug.slice(1) : "";
