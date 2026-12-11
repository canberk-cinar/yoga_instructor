import type { ReactNode } from "react";
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, View } from "react-native";

import { useT } from "../lib/auth";
import { useTheme } from "../theme";
import { Icon } from "./Icon";
import { Screen } from "./Surface";
import { Text } from "./Text";

/** The phone's AuthFlow frame: brand, back, title and lead over a scrolling form. */
export function AuthScreen({
  title,
  lead,
  onBack,
  children,
}: {
  title: string;
  lead?: string;
  onBack?: () => void;
  children: ReactNode;
}) {
  const t = useT();
  const { c } = useTheme();
  return (
    <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen edges={["top", "bottom"]}>
        <View style={styles.top}>
          {onBack ? (
            <Pressable
              onPress={onBack}
              accessibilityRole="button"
              accessibilityLabel={t.mobile.back}
              style={styles.back}
            >
              <Icon name="back" color={c.text} strokeWidth={2} />
            </Pressable>
          ) : null}
          <Text variant="h3" tone="brand">
            {t.brand}
          </Text>
        </View>
        <Text variant="title">{title}</Text>
        {lead ? <Text tone="secondary">{lead}</Text> : null}
        {children}
      </Screen>
    </KeyboardAvoidingView>
  );
}

/** A text link row: "Hesabın yok mu? Kayıt ol". */
export function LinkRow({ text, link, onPress }: { text?: string; link: string; onPress: () => void }) {
  return (
    <View style={styles.links}>
      {text ? <Text tone="secondary">{text}</Text> : null}
      <Pressable onPress={onPress} accessibilityRole="link" hitSlop={8} style={styles.link}>
        <Text variant="bodyStrong" tone="brand">
          {link}
        </Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  top: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 44 },
  back: { width: 44, height: 44, marginLeft: -10, alignItems: "center", justifyContent: "center" },
  links: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "center", gap: 6 },
  link: { minHeight: 40, justifyContent: "center" },
});
