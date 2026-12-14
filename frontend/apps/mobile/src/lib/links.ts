/**
 * Where a notification leads. The backend writes web routes; only the ones listed here are followed
 * (push data comes from outside the app), the rest land on the "soon" screen or the inbox.
 */
import type { Href } from "expo-router";

const DIRECT = ["/program", "/live", "/coach", "/progress", "/settings", "/explore", "/bookings"];
const LATER = ["/premium", "/trainer/studio"];

export function screenFor(link: unknown, title: string): Href {
  if (typeof link !== "string") return "/notifications";
  const message = /^\/messages\/([0-9a-fA-F-]{36})$/.exec(link);
  if (message) return `/messages/${message[1]}` as Href;
  const trainer = /^\/trainers\/([0-9a-fA-F-]{36})$/.exec(link);
  if (trainer) return `/trainers/${trainer[1]}` as Href;
  if (DIRECT.includes(link) || /^\/settings\/[a-z]+$/.test(link)) return link as Href;
  if (link === "/trainer") return "/open-trainer" as Href;
  if (link === "/trainer/profile") return { pathname: "/open-trainer", params: { to: "portfolio" } };
  if (LATER.some((p) => link === p || link.startsWith(`${p}/`) || link.startsWith(`${p}?`)))
    return { pathname: "/soon", params: { title } };
  return "/notifications";
}
