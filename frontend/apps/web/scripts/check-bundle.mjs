// Bundle budget (W11): fails the build when the entry chunk grows past the budget.
// The map (MapLibre) and live room (LiveKit) SDKs are lazy chunks with their own, looser limit.
import { readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const dir = join(import.meta.dirname, "..", "dist", "assets");
const KB = 1024;
const budgets = [
  [/^index-.*\.js$/, 520 * KB, "entry"],
  [/^(MapView|Room)-.*\.js$/, 1100 * KB, "lazy SDK"],
  [/\.js$/, 120 * KB, "route chunk"],
];
let failed = false;
for (const file of readdirSync(dir)) {
  const budget = budgets.find(([re]) => re.test(file));
  if (!budget) continue;
  const size = statSync(join(dir, file)).size;
  if (size > budget[1]) {
    console.error(`over budget: ${file} ${Math.round(size / KB)} kB > ${budget[1] / KB} kB (${budget[2]})`);
    failed = true;
  }
}
if (failed) process.exit(1);
console.log("bundle within budget");
