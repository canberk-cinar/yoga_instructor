export { branchLabel, validNationalId } from "@forma/shared/domain";

/** Multipart POST/PUT through the typed client: the browser sets the boundary. */
export const multipart = {
  bodySerializer: (b: unknown) => b as FormData,
  headers: { "Content-Type": null },
} as const;
