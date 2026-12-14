import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";

import { api } from "../lib/api";

/** The trainer's bookings, shared by the home screen, the requests tab and its badge. */
export function useTrainerBookings(enabled = true) {
  return useQuery({
    queryKey: ["bookings", "trainer"],
    enabled,
    refetchInterval: 60_000,
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "trainer" } } })),
  });
}
