import { messages } from "@forma/shared/i18n";
import { Redirect, Tabs } from "expo-router";

import { memberTabs, TabBar } from "../../src/components/TabBar";
import { useAuth } from "../../src/lib/auth";

/** Member tabs (MobileTabBar). Signed-out phones go to the welcome screen; trainer mode to /trainer. */
export default function MemberTabs() {
  const { status, mode } = useAuth();
  if (status === "anonymous") return <Redirect href="/welcome" />;
  if (mode === "trainer") return <Redirect href="/trainer" />;
  return (
    <Tabs
      screenOptions={{ headerShown: false }}
      tabBar={({ state, navigateToTab }) => (
        <TabBar
          items={memberTabs}
          label={messages.tr.mobile.tabs}
          active={state.routes[state.index]?.name ?? "index"}
          onPress={(name) => {
            const route = state.routes.find((r) => r.name === name);
            if (route) navigateToTab(route.key);
          }}
        />
      )}
    >
      {memberTabs.map((tab) => (
        <Tabs.Screen key={tab.key} name={tab.key} options={{ title: tab.label }} />
      ))}
    </Tabs>
  );
}
