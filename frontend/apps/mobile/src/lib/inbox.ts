import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { api } from "./api";
import { useT } from "./auth";
import { useFormat } from "./format";

/** Unread notifications plus unread conversations: the number on the bell. */
export function useUnread() {
  return useQuery({
    queryKey: ["unread"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const [n, m] = await Promise.all([
        unwrap(api.GET("/api/v1/notifications/unread-count")),
        unwrap(api.GET("/api/v1/conversations/unread-count")),
      ]);
      return n.unread + m.unread;
    },
  });
}

export function useRefreshInbox() {
  const qc = useQueryClient();
  return useCallback(
    () =>
      Promise.all(
        ["notifications", "unread", "conversations", "messages"].map((key) =>
          qc.invalidateQueries({ queryKey: [key] }),
        ),
      ),
    [qc],
  );
}

/** "Az önce", "5 dk önce", "Dün", "3 Ara". */
export function useWhen() {
  const t = useT();
  const { day } = useFormat();
  return (iso: string) => {
    const d = new Date(iso);
    const min = Math.round((Date.now() - d.getTime()) / 60_000);
    if (min < 1) return t.inbox.justNow;
    if (min < 60) return fill(t.inbox.minutesAgo, { n: min });
    if (min < 24 * 60 && d.getDate() === new Date().getDate())
      return fill(t.inbox.hoursAgo, { n: Math.round(min / 60) });
    if (min < 48 * 60) return t.inbox.yesterday;
    return day(iso);
  };
}
