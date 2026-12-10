import { Link, NavLink } from "react-router";

import { useT } from "../../lib/i18n";
import s from "./WebNav.module.css";

export type NavMode = "member" | "trainer";

const MEMBER = [
  ["today", "/"],
  ["coach", "/coaches"],
  ["program", "/program"],
  ["progress", "/progress"],
  ["explore", "/explore"],
  ["live", "/live"],
] as const;

const TRAINER = [
  ["calendar", "/trainer"],
  ["groups", "/trainer/groups"],
  ["myProfile", "/trainer/profile"],
  ["assistant", "/trainer/assistant"],
  ["studio", "/trainer/studio"],
  ["library", "/trainer/library"],
  ["students", "/trainer/students"],
  ["income", "/trainer/income"],
] as const;

/** The web top menu (design: WebNav). Member and trainer modes have separate links. */
export function WebNav({
  mode,
  initial = "?",
  unread = false,
}: {
  mode: NavMode;
  initial?: string;
  unread?: boolean;
}) {
  const t = useT();
  const links = mode === "trainer" ? TRAINER : MEMBER;
  return (
    <header className={s.header}>
      <Link to={mode === "trainer" ? "/trainer" : "/"} className={s.logo}>
        {t.brand}
        <span className={s.logoDot} aria-hidden="true" />
      </Link>
      <nav aria-label={t.nav.main} className={s.links}>
        {links.map(([key, to]) => (
          <NavLink key={key} to={to} end={to === "/" || to === "/trainer"} className={s.link}>
            {t.nav[key]}
          </NavLink>
        ))}
      </nav>
      <div className={s.right}>
        {mode === "member" ? (
          <>
            <Link to="/premium" className={s.premium}>
              {t.nav.premium}
            </Link>
            <Link to="/trainer" className={s.outline}>
              {t.nav.trainerMode}
            </Link>
          </>
        ) : (
          <Link to="/" className={s.outline}>
            {t.nav.userView}
          </Link>
        )}
        <Link
          to={mode === "trainer" ? "/trainer/inbox" : "/notifications"}
          className={s.round}
          aria-label={t.nav.notifications}
        >
          <svg
            aria-hidden="true"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7zM10 19a2 2 0 0 0 4 0" />
          </svg>
          {unread && <span className={s.badge} aria-hidden="true" />}
        </Link>
        <Link to="/settings" className={s.avatar} aria-label={t.nav.profile}>
          {initial}
        </Link>
      </div>
    </header>
  );
}
