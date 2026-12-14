/** A short-lived room ticket; the server decides who may enter and when. */
import { ApiError, unwrap } from "@forma/shared/api";
import type { Schemas } from "@forma/shared/api";

import { api } from "../lib/api";

export type RoomKind = "booking" | "class";

export function roomToken(kind: RoomKind, id: string): Promise<Schemas["RoomTokenOut"]> {
  return kind === "class"
    ? unwrap(api.POST("/api/v1/rooms/class/{class_id}/token", { params: { path: { class_id: id } } }))
    : unwrap(api.POST("/api/v1/rooms/booking/{booking_id}/token", { params: { path: { booking_id: id } } }));
}

export const roomError = (
  e: unknown,
  t: { live: { notConfigured: string; tooEarly: string; roomError: string } },
) => {
  const status = e instanceof ApiError ? e.status : 0;
  return status === 503 ? t.live.notConfigured : status === 409 ? t.live.tooEarly : t.live.roomError;
};
