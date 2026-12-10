/// <reference types="node" />
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { themeCss } from "@forma/shared/tokens";
import { expect, it } from "vitest";

it("src/styles/tokens.css matches the shared tokens (run npm run gen:tokens)", () => {
  const css = readFileSync(resolve(__dirname, "../styles/tokens.css"), "utf8");
  expect(css).toBe(themeCss());
});
