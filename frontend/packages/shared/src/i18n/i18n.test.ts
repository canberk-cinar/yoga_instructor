import { describe, expect, it } from "vitest";

import { messages } from "./index";

const keys = (o: object, prefix = ""): string[] =>
  Object.entries(o).flatMap(([k, v]) =>
    typeof v === "string" ? [prefix + k] : keys(v as object, `${prefix}${k}.`),
  );

describe("i18n", () => {
  it("every language has the same keys, none empty", () => {
    expect(keys(messages.en).sort()).toEqual(keys(messages.tr).sort());
    for (const lang of Object.values(messages)) {
      expect(JSON.stringify(lang)).not.toMatch(/""/);
    }
  });
});
