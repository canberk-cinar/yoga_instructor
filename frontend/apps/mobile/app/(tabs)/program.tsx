import { useRouter } from "expo-router";
import { StyleSheet, View } from "react-native";

import { Button } from "../../src/components/Button";
import { Avatar } from "../../src/components/Placeholder";
import { StateScreen } from "../../src/components/StateScreen";
import { Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { useT } from "../../src/lib/auth";

/** Program tab: the calendar arrives with M3; editing by chat already works. */
export default function ProgramTab() {
  const t = useT();
  const router = useRouter();
  return (
    <Screen>
      <View style={styles.row}>
        <Text variant="title" style={styles.fill}>
          {t.nav.program}
        </Text>
        <Avatar />
      </View>
      <StateScreen kind="soon" compact />
      <Button label={t.mobile.programChat} variant="secondary" onPress={() => router.push("/program-chat")} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  fill: { flex: 1 },
});
