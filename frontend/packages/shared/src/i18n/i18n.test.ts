import { describe, expect, it } from "vitest";

import { dativeTr, messages } from "./index";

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

it("Turkish dative follows vowel harmony", () => {
  expect(["Lina", "Atlas", "Tempo", "Nova", "Elif", "Mert", "Ömür"].map(dativeTr)).toEqual([
    "Lina'ya",
    "Atlas'a",
    "Tempo'ya",
    "Nova'ya",
    "Elif'e",
    "Mert'e",
    "Ömür'e",
  ]);
});
