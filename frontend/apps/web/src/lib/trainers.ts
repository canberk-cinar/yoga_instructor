import type { Catalog } from "@forma/shared/domain";

/** "yoga:vinyasa" → "Yoga · Vinyasa", "kuvvet" → "Kuvvet" (falls back to the slug). */
export function branchLabel(catalog: Catalog | undefined, slug: string): string {
  const [b, v] = slug.split(":");
  const branch = catalog?.branches.find((x) => x.slug === b);
  if (!branch) return slug;
  const variant = v ? branch.variants.find((x) => x.slug === v) : undefined;
  return variant ? `${branch.tr} · ${variant.tr}` : branch.tr;
}

/** Valid Turkish national ID (the same checksum the server applies). */
export function validNationalId(v: string): boolean {
  if (!/^[1-9]\d{10}$/.test(v)) return false;
  const d = [...v].map(Number);
  const odd = d[0]! + d[2]! + d[4]! + d[6]! + d[8]!;
  const even = d[1]! + d[3]! + d[5]! + d[7]!;
  return (odd * 7 - even) % 10 === d[9] && d.slice(0, 10).reduce((a, b) => a + b, 0) % 10 === d[10];
}

/** Multipart POST/PUT through the typed client: the browser sets the boundary. */
export const multipart = {
  bodySerializer: (b: unknown) => b as FormData,
  headers: { "Content-Type": null },
} as const;
