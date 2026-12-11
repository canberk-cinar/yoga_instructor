/**
 * The shared states from the StateScreens / MobileStates artboards: loading, error, offline,
 * empty, cancelled, denied, and "soon" for screens the app does not have yet.
 */
import type { Messages } from "@forma/shared/i18n";
import { ActivityIndicator, StyleSheet, View } from "react-native";

import { useT } from "../lib/auth";
import { type Palette, radius, useTheme } from "../theme";
import { Button } from "./Button";
import { Icon, type IconName } from "./Icon";
import { Text } from "./Text";

export type StateKind = "loading" | "error" | "offline" | "empty" | "cancelled" | "denied" | "soon";

type Preset = Record<
  StateKind,
  {
    icon: IconName | null;
    bg: keyof Palette;
    fg: keyof Palette;
    title: string;
    body?: string;
    action?: string;
  }
>;

const presets = (m: Messages): Preset => {
  const t = m.states;
  return {
    loading: { icon: null, bg: "brandLight", fg: "brandText", title: t.loading },
    error: {
      icon: "alert",
      bg: "warningBg",
      fg: "warningText",
      title: t.errorTitle,
      body: t.errorBody,
      action: t.retry,
    },
    offline: {
      icon: "wifiOff",
      bg: "warningBg",
      fg: "warningText",
      title: t.reconnect,
      body: t.offline,
      action: t.reconnect,
    },
    empty: { icon: "inbox", bg: "subtle", fg: "textSecondary", title: t.emptyTitle },
    cancelled: { icon: "x", bg: "negativeBg", fg: "negativeText", title: t.cancelled },
    denied: { icon: "lock", bg: "subtle", fg: "textSecondary", title: t.deniedTitle, body: t.deniedBody },
    soon: {
      icon: "sparkle",
      bg: "brandLight",
      fg: "brandText",
      title: m.mobile.soonTitle,
      body: m.mobile.soonBody,
    },
  };
};

export interface StateScreenProps {
  kind: StateKind;
  title?: string;
  body?: string;
  actionLabel?: string;
  onAction?: () => void;
  /** Inside a card on a screen, instead of filling the screen. */
  compact?: boolean;
}

export function StateScreen({ kind, title, body, actionLabel, onAction, compact = false }: StateScreenProps) {
  const { c } = useTheme();
  const p = presets(useT())[kind];
  const label = actionLabel ?? p.action;
  return (
    <View
      accessibilityRole={kind === "error" || kind === "offline" ? "alert" : "summary"}
      accessibilityLiveRegion={kind === "loading" ? "polite" : undefined}
      style={[
        styles.box,
        compact ? [styles.compact, { backgroundColor: c.card, borderColor: c.line }] : styles.full,
      ]}
    >
      <View style={[styles.badge, { backgroundColor: c[p.bg] }]}>
        {p.icon ? (
          <Icon name={p.icon} color={c[p.fg]} size={26} strokeWidth={2} />
        ) : (
          <ActivityIndicator color={c[p.fg]} />
        )}
      </View>
      <Text variant="h3" style={styles.center}>
        {title ?? p.title}
      </Text>
      {(body ?? p.body) ? (
        <Text tone="secondary" style={styles.center}>
          {body ?? p.body}
        </Text>
      ) : null}
      {label && onAction ? <Button label={label} variant="secondary" onPress={onAction} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { alignItems: "center", gap: 10, padding: 24 },
  full: { flex: 1, justifyContent: "center" },
  compact: { borderRadius: radius.card, borderWidth: 1 },
  badge: { width: 56, height: 56, borderRadius: 999, alignItems: "center", justifyContent: "center" },
  center: { textAlign: "center", maxWidth: 320 },
});
