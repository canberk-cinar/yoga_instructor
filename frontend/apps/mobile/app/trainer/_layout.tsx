import { Redirect, Tabs } from "expo-router";

import { TabBar, trainerTabs } from "../../src/components/TabBar";
import { useT } from "../../src/lib/auth";
import { useTabGate } from "../../src/lib/gate";

/** Trainer tabs (MobileTrainerTabBar), only in trainer mode of an approved trainer. */
export default function TrainerTabs() {
  const t = useT();
  const gate = useTabGate("trainer", "trainer");
  if (gate) return <Redirect href={gate} />;
  return (
    <Tabs
      screenOptions={{ headerShown: false }}
      tabBar={({ state, navigateToTab }) => (
        <TabBar
          items={trainerTabs(t)}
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
