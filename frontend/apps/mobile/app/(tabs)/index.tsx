import { fill } from "@forma/shared/i18n";
import { StyleSheet, View } from "react-native";

import { Avatar } from "../../src/components/Placeholder";
import { StateScreen } from "../../src/components/StateScreen";
import { Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { greetingKey, useAuth, useT } from "../../src/lib/auth";

/** Bugün: the MobileHome header for now; the hero, week strip and cards come with M3. */
export default function Today() {
  const t = useT();
  const { me } = useAuth();
  const now = new Date();
  const locale = me?.profile.locale === "en" ? "en-GB" : "tr-TR";
  const name = me?.user.display_name?.split(" ")[0] ?? "";
  // "Cuma, 11 Aralık" as in MobileHome (the tr locale alone puts the weekday last)
  const date = `${now.toLocaleDateString(locale, { weekday: "long" })}, ${now.toLocaleDateString(locale, { day: "numeric", month: "long" })}`;
  return (
    <Screen>
      <View style={styles.row}>
        <View style={styles.fill}>
          <Text variant="label" tone="secondary">
            {date}
          </Text>
          <Text variant="title">
            {fill(t.mobile[greetingKey(now.getHours())], { name }).replace(/, $/, "")}
          </Text>
        </View>
        <Avatar />
      </View>
      <StateScreen kind="soon" compact />
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  fill: { flex: 1, gap: 2 },
});
