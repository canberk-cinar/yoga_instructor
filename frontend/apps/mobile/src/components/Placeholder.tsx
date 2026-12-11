import { useRouter } from "expo-router";
import { Pressable, StyleSheet, View } from "react-native";

import { useAuth, useT } from "../lib/auth";
import { useTheme } from "../theme";
import { StateScreen } from "./StateScreen";
import { Screen } from "./Surface";
import { Text } from "./Text";

/** Avatar button (top right on every tab): opens the account screen with the mode switch. */
export function Avatar() {
  const { c } = useTheme();
  const t = useT();
  const { me } = useAuth();
  const router = useRouter();
  const name = me?.user.display_name || me?.user.email || "?";
  return (
    <Pressable
      onPress={() => router.push("/profile")}
      accessibilityRole="button"
      accessibilityLabel={t.nav.profile}
      style={[styles.avatar, { backgroundColor: c.subtle }]}
    >
      <Text variant="bodyStrong">{name.slice(0, 1).toLocaleUpperCase("tr")}</Text>
    </Pressable>
  );
}

/** A tab whose screen arrives in a later mobile phase: title, avatar, and the "soon" state. */
export function Placeholder({ title }: { title: string }) {
  return (
    <Screen>
      <View style={styles.row}>
        <Text variant="title" style={styles.fill}>
          {title}
        </Text>
        <Avatar />
      </View>
      <StateScreen kind="soon" compact />
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  fill: { flex: 1 },
  avatar: { width: 44, height: 44, borderRadius: 999, alignItems: "center", justifyContent: "center" },
});
