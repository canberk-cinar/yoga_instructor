import { useRouter } from "expo-router";

import { MenuList } from "../../src/components/MenuList";
import { Header, Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { useT } from "../../src/lib/auth";
import { SECTIONS, sectionBadge } from "../../src/settings/sections";
import { useTheme } from "../../src/theme";
import { RequireAccount } from "../../src/components/RequireAccount";

/** MobileSettings: the SettingsPanel sections as a list; each opens its own screen. */
function SettingsIndexScreen() {
  const t = useT();
  const { scheme } = useTheme();
  const router = useRouter();
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.mobile.settings} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <Text tone="secondary">{t.settings.lead}</Text>
        <MenuList
          items={SECTIONS.map((k) => ({
            label: t.settings[k],
            badge: sectionBadge(k, scheme),
            onPress: () => router.push(`/settings/${k}`),
          }))}
        />
      </Screen>
    </Screen>
  );
}

export default function SettingsIndex() {
  return (
    <RequireAccount>
      <SettingsIndexScreen />
    </RequireAccount>
  );
}
