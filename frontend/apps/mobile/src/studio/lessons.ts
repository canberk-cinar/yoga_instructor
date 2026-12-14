import { unwrap } from "@forma/shared/api";
import type { Lesson } from "@forma/shared/domain";
import { useQuery } from "@tanstack/react-query";

import { api } from "../lib/api";

/** The trainer's own lessons: the library's second tab and the lesson pickers. */
export function useMyLessons(enabled = true) {
  return useQuery({
    queryKey: ["my-lessons"],
    enabled,
    queryFn: async () => (await unwrap(api.GET("/api/v1/trainer/lessons"))) as unknown as Lesson[],
  });
}
