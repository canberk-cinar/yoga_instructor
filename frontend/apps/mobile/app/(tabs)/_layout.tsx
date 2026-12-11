import { Redirect, Tabs } from "expo-router";

import { memberTabs, TabBar } from "../../src/components/TabBar";
import { useT } from "../../src/lib/auth";
import { useTabGate } from "../../src/lib/gate";

/** Member tabs (MobileTabBar). Signed-out phones go to the welcome screen; trainer mode to /trainer. */
export default function MemberTabs() {
  const t = useT();
  const gate = useTabGate("(tabs)", "member");
  if (gate) return <Redirect href={gate} />;
  return (
    <Tabs
      screenOptions={{ headerShown: false }}
      tabBar={({ state, navigateToTab }) => (
        <TabBar
          items={memberTabs(t)}
          label={t.mobile.tabs}
          active={state.routes[state.index]?.name ?? "index"}
          onPress={(name) => {
            const route = state.routes.find((r) => r.name === name);
            if (route) navigateToTab(route.key);
          }}
        />
      )}
    >
      {memberTabs(t).map((tab) => (
        <Tabs.Screen key={tab.key} name={tab.key} options={{ title: tab.label }} />
      ))}
    </Tabs>
  );
}
