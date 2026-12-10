import { unwrap } from "@forma/shared/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./api";

export const useToday = () =>
  useQuery({ queryKey: ["today"], queryFn: () => unwrap(api.GET("/api/v1/today")) });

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

export function useWriteProgram() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/program", {})),
    onSuccess: (program) => {
      qc.setQueryData(["program"], program);
      void qc.invalidateQueries({ queryKey: ["today"] });
      void qc.invalidateQueries({ queryKey: ["unread"] }); // the coach left a "program ready" notice
    },
  });
}

export const greeting = (t: { morning: string; hello: string; evening: string }, now = new Date()) =>
  now.getHours() < 11 ? t.morning : now.getHours() < 18 ? t.hello : t.evening;
