/** kuruş → "650" or "650,50" (Turkish formatting). */
export function lira(kurus: number): string {
  return (kurus / 100).toLocaleString("tr-TR", {
    minimumFractionDigits: kurus % 100 ? 2 : 0,
    maximumFractionDigits: 2,
  });
}

/** Leaves the app for the provider's hosted card page (the fake provider's page is inside the app). */
export function goToCheckout(pageUrl: string): void {
  window.location.assign(pageUrl);
}
