import { unwrap } from "@forma/shared/api";
import { fill } from "@forma/shared/i18n";
import { useQueries, useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Linking } from "react-native";

import { Button } from "../../src/components/Button";
import { MenuList } from "../../src/components/MenuList";
import { Page } from "../../src/components/Page";
import { RequireAccount } from "../../src/components/RequireAccount";
import { StateScreen } from "../../src/components/StateScreen";
import { Card } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { api } from "../../src/lib/api";
import { useT } from "../../src/lib/auth";

function Gym() {
  const t = useT();
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const gym = useQuery({
    queryKey: ["gym", id],
    queryFn: () => unwrap(api.GET("/api/v1/gyms/{gym_id}", { params: { path: { gym_id: id } } })),
  });
  const trainers = useQueries({
    queries: (gym.data?.trainer_ids ?? []).map((tid) => ({
      queryKey: ["trainer", tid],
      queryFn: () =>
        unwrap(api.GET("/api/v1/trainers/{trainer_id}", { params: { path: { trainer_id: tid } } })),
    })),
  });
  const g = gym.data;
  if (!g)
    return (
      <Page title={t.booking.tabGyms}>
        <StateScreen kind={gym.isError ? "error" : "loading"} onAction={() => void gym.refetch()} />
      </Page>
    );
  // Both come from OpenStreetMap, which anyone can edit: only web addresses are opened.
  const site = g.tags.website ?? g.tags["contact:website"];
  const people = trainers.flatMap((q) => (q.data ? [q.data] : []));
  return (
    <Page title={g.name}>
      <Card>
        {g.address ? <Text>{g.address}</Text> : null}
        {g.tags.opening_hours ? (
          <Text variant="label" tone="secondary">
            {t.booking.hours}: {g.tags.opening_hours}
          </Text>
        ) : null}
        <Button
          label={t.booking.directions}
          onPress={() =>
            void Linking.openURL(`https://www.openstreetmap.org/directions?to=${g.lat}%2C${g.lon}`)
          }
        />
        {site && /^https?:\/\//.test(site) ? (
          <Button label={t.booking.website} variant="secondary" onPress={() => void Linking.openURL(site)} />
        ) : null}
      </Card>
      <Text variant="h3">{fill(t.booking.trainersHere, { n: g.trainers })}</Text>
      {g.trainers === 0 ? <Text tone="secondary">{t.booking.noTrainersHere}</Text> : null}
      {people.length ? (
        <MenuList
          items={people.map((p) => ({
            label: p.display_name,
            onPress: () => router.push(`/trainers/${p.user_id}`),
          }))}
        />
      ) : null}
      <Text variant="small" tone="secondary">
        {t.booking.attribution}
      </Text>
    </Page>
  );
}

export default function GymScreen() {
  return (
    <RequireAccount>
      <Gym />
    </RequireAccount>
  );
}
