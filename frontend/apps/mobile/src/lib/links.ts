/**
 * Where a notification leads. The backend writes web routes; only the ones listed here are followed
 * (push data comes from outside the app), the rest land on the inbox.
 */
import type { Href } from "expo-router";

const DIRECT = ["/program", "/live", "/coach", "/progress", "/settings", "/explore", "/bookings", "/premium"];

export function screenFor(link: unknown): Href {
  if (typeof link !== "string") return "/notifications";
  const message = /^\/messages\/([0-9a-fA-F-]{36})$/.exec(link);
  if (message) return `/messages/${message[1]}` as Href;
  const trainer = /^\/trainers\/([0-9a-fA-F-]{36})$/.exec(link);
  if (trainer) return `/trainers/${trainer[1]}` as Href;
  if (DIRECT.includes(link) || /^\/settings\/[a-z]+$/.test(link)) return link as Href;
  if (link === "/trainer") return "/open-trainer" as Href;
  if (link === "/trainer/profile") return { pathname: "/open-trainer", params: { to: "portfolio" } };
  if (link === "/consents/shorts") return "/video-consents";
  if (link === "/trainer/studio" || link.startsWith("/trainer/studio?"))
    return { pathname: "/open-trainer", params: { to: "shorts" } };
  return "/notifications";
}
