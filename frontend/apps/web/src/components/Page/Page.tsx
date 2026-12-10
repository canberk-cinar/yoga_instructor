import { type ReactNode, useEffect } from "react";
import { Outlet, useLocation } from "react-router";

import { useAuth } from "../../lib/auth";
import { WebNav } from "../WebNav/WebNav";
import s from "./Page.module.css";

/** Nav + routed page. The trainer menu shows under /trainer. */
export function AppShell() {
  const { pathname } = useLocation();
  const { me } = useAuth();
  const mode = pathname === "/trainer" || pathname.startsWith("/trainer/") ? "trainer" : "member";
  const initial = (me?.user.display_name || me?.user.email || "?").trim()[0]!.toLocaleUpperCase("tr");
  return (
    <>
      <a href="#main" className="visually-hidden">
        İçeriğe geç
      </a>
      <WebNav mode={mode} initial={initial} />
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
