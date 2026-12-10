import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { expect } from "@playwright/test";

interface Mail {
  to: string;
  subject: string;
  body: string;
}

/** The newest message for `to`, waiting for it to arrive (the backend writes one JSON file per mail). */
export async function lastMail(to: string, after = 0): Promise<Mail> {
  const dir = process.env.E2E_MAIL_DIR!;
  let found: Mail | undefined;
  await expect
    .poll(
      () => {
        const files = readdirSync(dir)
          .filter((f) => f.endsWith(".json") && Number(f.split("-")[0]) > after)
          .sort();
        found = files
          .map((f) => JSON.parse(readFileSync(join(dir, f), "utf8")) as Mail)
          .reverse()
          .find((m) => m.to === to.toLowerCase());
        return Boolean(found);
      },
      { timeout: 10_000 },
    )
    .toBe(true);
  return found!;
}

export const nowNs = () => BigInt(Date.now()) * 1_000_000n;
