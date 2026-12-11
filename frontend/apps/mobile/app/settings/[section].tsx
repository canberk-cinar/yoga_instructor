import { Redirect, useLocalSearchParams, useRouter } from "expo-router";

import { Header, Screen } from "../../src/components/Surface";
import { useT } from "../../src/lib/auth";
import { DataSection } from "../../src/settings/DataSection";
import { NotificationsSection } from "../../src/settings/NotificationsSection";
import { PrivacySection } from "../../src/settings/PrivacySection";
import { ProfileSection } from "../../src/settings/ProfileSection";
import { SECTIONS, type Section } from "../../src/settings/sections";
import { SecuritySection } from "../../src/settings/SecuritySection";
import { RequireAccount } from "../../src/components/RequireAccount";

/** One settings section per screen (MobileSettingsPrivacy is /settings/privacy). */
function SettingsSectionScreen() {
  const t = useT();
  const router = useRouter();
  const { section } = useLocalSearchParams<{ section: string }>();
  if (!SECTIONS.includes(section as Section)) return <Redirect href="/settings" />;
  const s = section as Section;
  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.settings[s]} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        {s === "profile" ? <ProfileSection /> : null}
        {s === "notifications" ? <NotificationsSection /> : null}
        {s === "privacy" ? <PrivacySection /> : null}
        {s === "data" ? <DataSection /> : null}
        {s === "security" ? <SecuritySection /> : null}
      </Screen>
    </Screen>
  );
}

export default function SettingsSection() {
  return (
    <RequireAccount>
      <SettingsSectionScreen />
    </RequireAccount>
  );
}
