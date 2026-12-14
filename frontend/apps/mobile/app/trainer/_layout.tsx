import { Redirect, Tabs } from "expo-router";

import { TabBar, trainerTabs } from "../../src/components/TabBar";
import { useT } from "../../src/lib/auth";
import { useTabGate } from "../../src/lib/gate";
import { useTrainerBookings } from "../../src/trainer/bookings";

/** Trainer tabs (MobileTrainerTabBar), only in trainer mode of an approved trainer. */
export default function TrainerTabs() {
  const t = useT();
  const gate = useTabGate("trainer", "trainer");
  const pending = useTrainerBookings(!gate).data?.filter((b) => b.status === "requested" && !b.ended).length;
  const items = trainerTabs(t).map((tab) => (tab.key === "requests" ? { ...tab, badge: pending } : tab));
  if (gate) return <Redirect href={gate} />;
  return (
    <Tabs
      screenOptions={{ headerShown: false }}
      tabBar={({ state, navigateToTab }) => (
        <TabBar
          items={items}
          label={t.mobile.trainerTabs}
          active={state.routes[state.index]?.name ?? "index"}
          onPress={(name) => {
            const route = state.routes.find((r) => r.name === name);
            if (route) navigateToTab(route.key);
          }}
        />
      )}
    >
      {trainerTabs(t).map((tab) => (
        <Tabs.Screen key={tab.key} name={tab.key} options={{ title: tab.label }} />
      ))}
    </Tabs>
  );
}
