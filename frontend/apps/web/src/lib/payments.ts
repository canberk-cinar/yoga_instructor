export { lira } from "@forma/shared/domain";

/** Leaves the app for the provider's hosted card page (the fake provider's page is inside the app). */
export function goToCheckout(pageUrl: string): void {
  window.location.assign(pageUrl);
}
