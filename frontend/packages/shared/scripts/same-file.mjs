// Fails when the committed generated file differs from a fresh generation (stale API types).
import { readFileSync } from "node:fs";

const [fresh, committed] = process.argv.slice(2);
if (readFileSync(fresh, "utf8") !== readFileSync(committed, "utf8")) {
  console.error(`${committed} is stale: run "npm run gen:api" (after exporting backend/openapi).`);
  process.exit(1);
}
