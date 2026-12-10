// Writes src/styles/tokens.css from the shared design tokens (a test checks it is current).
import { writeFileSync } from "node:fs";

import { themeCss } from "../../../packages/shared/src/tokens/index.ts";

const target = new URL("../src/styles/tokens.css", import.meta.url);
writeFileSync(target, themeCss());
console.log(`wrote ${target.pathname}`);
