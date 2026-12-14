/** Links from outside (forma:// or the web address): web-only paths are mapped to their screens. */
import { fromWebLink } from "../src/lib/links";

export function redirectSystemPath({ path }: { path: string; initial: boolean }): string {
  return fromWebLink(path);
}
