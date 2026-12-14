import { unwrap } from "@forma/shared/api";
import { dayCategory } from "@forma/shared/domain";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { categoryColors, type Palette, type Scheme } from "../theme";
import { api } from "./api";
import { savePlan } from "./offline";

export const useToday = () =>
  useQuery({
    queryKey: ["today"],
    queryFn: async () => {
      const today = await unwrap(api.GET("/api/v1/today"));
      savePlan({ today });
      return today;
    },
  });

/** The active program; `null` when none was written yet (404). */
export const useProgram = () =>
  useQuery({
    queryKey: ["program"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/program");
      if (response.status !== 404 && (!response.ok || !data))
        throw new Error(`program: HTTP ${response.status}`);
      const program = response.status === 404 ? null : data!;
      savePlan({ program });
      return program;
    },
  });

/** Writes (or rewrites) the 4-week program from the profile. */
export function useWriteProgram() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/program", {})),
    onSuccess: (program) => {
      qc.setQueryData(["program"], program);
      void qc.invalidateQueries({ queryKey: ["today"] });
    },
  });
}

export const coachName = (slug: string | null | undefined) =>
  slug ? slug[0]!.toUpperCase() + slug.slice(1) : "";

export const isoDay = (d: Date) => d.toISOString().slice(0, 10);

/** Colours of a training day by its type (one colour per kind of day); rest days are neutral. */
export function dayColors(dayType: string, scheme: Scheme, c: Palette) {
  const cat = dayCategory(dayType);
  if (!cat) return { bg: c.page, text: c.textSecondary, accent: c.lineMuted };
  return categoryColors(cat, scheme);
}
