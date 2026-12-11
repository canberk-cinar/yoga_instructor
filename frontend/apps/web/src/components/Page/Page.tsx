import { type ReactNode, useEffect } from "react";
import { Outlet, useLocation } from "react-router";

import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { WebNav } from "../WebNav/WebNav";
import s from "./Page.module.css";

/** Nav + routed page. The trainer menu shows under /trainer. */
export function AppShell() {
  const { pathname } = useLocation();
  const { me } = useAuth();
  const inTrainerArea = pathname === "/trainer" || pathname.startsWith("/trainer/");
  // The trainer menu is for approved trainers; applicants keep the member menu.
  const mode = inTrainerArea && me?.trainer.status === "approved" ? "trainer" : "member";
  const unread = useQuery({
    queryKey: ["unread"],
    enabled: !!me,
    refetchInterval: 60_000,
    queryFn: async () => {
      const [n, m] = await Promise.all([
        unwrap(api.GET("/api/v1/notifications/unread-count")),
        unwrap(api.GET("/api/v1/conversations/unread-count")),
      ]);
      return n.unread + m.unread;
    },
  });
  const { refetch } = unread;
  useEffect(() => {
    if (me) void refetch(); // events that write notifications usually end in a navigation
  }, [pathname, me, refetch]);
  const initial = (me?.user.display_name || me?.user.email || "?").trim()[0]!.toLocaleUpperCase("tr");
  return (
    <>
      <a href="#main" className="visually-hidden">
        İçeriğe geç
      </a>
      <WebNav mode={mode} initial={initial} unread={unread.data ?? 0} admin={!!me?.admin} />
      <Outlet />
    </>
  );
}

/** Page container with the design's max width; sets the document title. */
export function Page({
  title,
  heading,
  children,
}: {
  title: string;
  heading?: ReactNode;
  children: ReactNode;
}) {
  useEffect(() => {
    document.title = `${title} · Forma`;
  }, [title]);
  return (
    <main id="main" className={s.main}>
      <div className={s.inner}>
        {heading === undefined ? <h1 className={s.title}>{title}</h1> : heading}
        {children}
      </div>
    </main>
  );
}
