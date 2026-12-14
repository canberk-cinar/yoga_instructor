/** The top of both home screens: date, greeting, the bell and the way to the profile. */
import { fill } from "@forma/shared/i18n";
import { useRouter } from "expo-router";
import { Pressable, StyleSheet, View } from "react-native";

import { greetingKey, useAuth, useLocale, useT } from "../lib/auth";
import { useUnread } from "../lib/inbox";
import { useTheme } from "../theme";
import { Icon } from "./Icon";
import { Avatar } from "./Placeholder";
import { Text } from "./Text";

export function HomeHeader() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const { me } = useAuth();
  const locale = useLocale();
  const unread = useUnread().data ?? 0;
  const now = new Date();
  const name = me?.user.display_name?.split(" ")[0] ?? "";
  // "Cuma, 11 Aralık" as in MobileHome (the tr locale alone puts the weekday last)
  const date = `${now.toLocaleDateString(locale, { weekday: "long" })}, ${now.toLocaleDateString(locale, { day: "numeric", month: "long" })}`;
  return (
    <View style={styles.row}>
      <View style={styles.fill}>
        <Text variant="label" tone="secondary">
          {date}
        </Text>
        <Text variant="title">
          {fill(t.mobile[greetingKey(now.getHours())], { name }).replace(/, $/, "")}
        </Text>
      </View>
      <Pressable
        onPress={() => router.push("/notifications")}
        accessibilityRole="button"
        accessibilityLabel={unread ? fill(t.inbox.navUnread, { n: unread }) : t.nav.notifications}
        style={[styles.bell, { backgroundColor: c.card, borderColor: c.line }]}
      >
        <Icon name="bell" size={20} color={c.text} strokeWidth={1.9} />
        {unread ? <View style={[styles.badge, { backgroundColor: c.brand }]} /> : null}
      </Pressable>
      <Avatar />
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  fill: { flex: 1 },
  badge: { position: "absolute", top: 9, right: 9, width: 10, height: 10, borderRadius: 999 },
  bell: {
    width: 44,
    height: 44,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
});
