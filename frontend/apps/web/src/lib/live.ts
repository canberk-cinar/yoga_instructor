/** The room is open from 15 minutes before the start until 15 minutes after the end (as on the server). */
export function roomOpen(startsAt: string, minutes: number, now = Date.now()): boolean {
  const start = new Date(startsAt).getTime();
  return now >= start - 15 * 60_000 && now <= start + (minutes + 15) * 60_000;
}
