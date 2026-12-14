/** The browser preview has the web app's own map; here only the list is shown. */
import { StyleSheet, View } from "react-native";

import { Text } from "../components/Text";
import { useT } from "../lib/auth";
import { useTheme } from "../theme";
import type { GymMapProps } from "./mapTypes";

export function GymMap(_props: GymMapProps) {
  const t = useT();
  const { c } = useTheme();
  return (
    <View style={[styles.missing, { backgroundColor: c.subtle }]}>
      <Text variant="label" tone="secondary">
        {t.mobile.mapUnavailable}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  missing: { paddingHorizontal: 20, paddingVertical: 14, marginTop: 8 },
});
