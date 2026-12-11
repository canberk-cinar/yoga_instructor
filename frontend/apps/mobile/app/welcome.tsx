import { messages } from "@forma/shared/i18n";
import { Redirect, useRouter } from "expo-router";
import { StyleSheet, View } from "react-native";
import Svg, { Circle } from "react-native-svg";

import { Button } from "../src/components/Button";
import { Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { useAuth } from "../src/lib/auth";
import { color, radius } from "../src/theme";

const t = messages.tr;

/** First screen for a signed-out phone: the dark brand hero and the way in. */
export default function Welcome() {
  const router = useRouter();
  const { status } = useAuth();
  if (status === "ready") return <Redirect href="/" />;
  const white = "#FFFFFF";
  return (
    <Screen scroll={false}>
      <View style={[styles.hero, { backgroundColor: color.brandDark[0] }]}>
        <Svg width={380} height={380} viewBox="0 0 380 380" style={styles.rings} pointerEvents="none">
          {[90, 140, 188].map((r, i) => (
            <Circle
              key={r}
              cx={190}
              cy={190}
              r={r}
              stroke={white}
              strokeOpacity={0.07 - i * 0.01}
              strokeWidth={2}
              fill="none"
            />
          ))}
        </Svg>
        <Text variant="h3" color={color.lime[0]}>
          {t.brand}
        </Text>
        <Text variant="display" color={white}>
          {t.auth.tagline}
        </Text>
        <Text color="rgba(255,255,255,0.8)">{t.mobile.welcomeLead}</Text>
        <Button
          label={t.auth.login}
          variant="lime"
          size="lg"
          icon="arrow"
          onPress={() => router.push("/login")}
        />
      </View>
      <Button label={t.mobile.designSystem} variant="ghost" onPress={() => router.push("/design")} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  hero: {
    flex: 1,
    borderRadius: radius.hero,
    padding: 24,
    gap: 16,
    justifyContent: "flex-end",
    overflow: "hidden",
  },
  rings: { position: "absolute", right: -170, top: -150 },
});
