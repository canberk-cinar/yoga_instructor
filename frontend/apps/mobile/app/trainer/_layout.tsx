import { messages } from "@forma/shared/i18n";
import { Redirect, Tabs } from "expo-router";

import { TabBar, trainerTabs } from "../../src/components/TabBar";
import { useAuth } from "../../src/lib/auth";

/** Trainer tabs (MobileTrainerTabBar), only in trainer mode of an approved trainer. */
export default function TrainerTabs() {
  const { status, mode } = useAuth();
  if (status === "anonymous") return <Redirect href="/welcome" />;
  if (mode !== "trainer") return <Redirect href="/" />;
  return (
    <Tabs
      screenOptions={{ headerShown: false }}
      tabBar={({ state, navigateToTab }) => (
        <TabBar
          items={trainerTabs}
          label={messages.tr.mobile.trainerTabs}
          active={state.routes[state.index]?.name ?? "index"}
          onPress={(name) => {
            const route = state.routes.find((r) => r.name === name);
            if (route) navigateToTab(route.key);
          }}
        />
      )}
    >
      {trainerTabs.map((tab) => (
        <Tabs.Screen key={tab.key} name={tab.key} options={{ title: tab.label }} />
      ))}
    </Tabs>
  );
}
