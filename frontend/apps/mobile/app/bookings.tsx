import { unwrap } from "@forma/shared/api";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { useEffect } from "react";
import { AppState } from "react-native";

import { BookingCard } from "../src/booking/BookingCard";
import { Button } from "../src/components/Button";
import { Page } from "../src/components/Page";
import { RequireAccount } from "../src/components/RequireAccount";
import { StateScreen } from "../src/components/StateScreen";
import { Text } from "../src/components/Text";
import { api } from "../src/lib/api";
import { useT } from "../src/lib/auth";

function Bookings() {
  const t = useT();
  const router = useRouter();
  const list = useQuery({
    queryKey: ["bookings", "member"],
    queryFn: () => unwrap(api.GET("/api/v1/bookings", { params: { query: { role: "member" } } })),
  });
  const { refetch } = list;
  useEffect(() => {
    // Coming back from the payment page (on Android it opens beside the app) shows the new state.
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void refetch();
    });
    return () => sub.remove();
  }, [refetch]);
  const items = list.data ?? [];
  const next = items
    .filter((b) => !b.ended && (b.status === "requested" || b.status === "confirmed"))
    .reverse();
  const past = items.filter((b) => !next.includes(b));
  return (
    <Page title={t.booking.bookingsTitle}>
      {list.isPending ? <StateScreen kind="loading" compact /> : null}
      {list.isError ? <StateScreen kind="error" compact onAction={() => void refetch()} /> : null}
      {list.data && !items.length ? (
        <>
          <StateScreen kind="empty" compact title={t.booking.bookingsEmpty} />
          <Button label={t.booking.findTrainer} onPress={() => router.push("/explore")} />
        </>
      ) : null}
      {next.length ? <Text variant="h3">{t.booking.upcoming}</Text> : null}
      {next.map((b) => (
        <BookingCard key={b.booking_id} b={b} />
      ))}
      {past.length ? <Text variant="h3">{t.booking.past}</Text> : null}
      {past.map((b) => (
        <BookingCard key={b.booking_id} b={b} />
      ))}
    </Page>
  );
}

export default function BookingsScreen() {
  return (
    <RequireAccount>
      <Bookings />
    </RequireAccount>
  );
}
