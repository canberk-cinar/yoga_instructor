import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { Redirect, useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useRef } from "react";
import { StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { CoachMark } from "../src/components/CoachMark";
import { Icon } from "../src/components/Icon";
import { Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { type Mode, useAuth, useT } from "../src/lib/auth";
import { radius, useTheme } from "../src/theme";
import { RequireAccount } from "../src/components/RequireAccount";

/** MobileModeSwitch: the switch happens on arrival; "Undo" puts the previous mode back. */
function ModeSwitchScreen() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const { to } = useLocalSearchParams<{ to?: Mode }>();
  const { me, mode, canTrain, setMode } = useAuth();
  const target: Mode = to === "trainer" ? "trainer" : "member";
  const previous = useRef<Mode>(mode);

  useEffect(() => {
    if (target === "member" || canTrain) setMode(target);
  }, [target, canTrain, setMode]);

  if (!me) return null;
  if (target === "trainer" && !canTrain) return <Redirect href="/profile" />;
  const name = me.user.display_name || me.user.email;
  const trainer = target === "trainer";
  const points = (trainer ? t.mobile.trainerPoints : t.mobile.memberPoints).split("|");
  const learnerMark = (me.profile.coach as CoachSlug | null) ?? "atlas";
  const initial = name.slice(0, 1).toLocaleUpperCase("tr");

  return (
    <Screen edges={["top", "bottom"]}>
      <View style={styles.marks}>
        <View style={[styles.mark, styles.dim]}>
          {trainer ? (
            <CoachMark who={learnerMark} size={56} label={t.mobile.learner} />
          ) : (
            <CoachMark who="human" size={56} initials={initial} label={t.mobile.trainer} />
          )}
          <Text variant="small" tone="secondary">
            {trainer ? t.mobile.learner : t.mobile.trainer}
          </Text>
        </View>
        <Icon name="arrow" size={32} color={c.brand} strokeWidth={2} />
        <View style={styles.mark}>
          {trainer ? (
            <CoachMark who="human" size={88} initials={initial} label={t.mobile.trainer} />
          ) : (
            <CoachMark who={learnerMark} size={88} label={t.mobile.learner} />
          )}
          <Text variant="small" color={c.brandOnLight}>
            {trainer ? t.mobile.trainer : t.mobile.learner}
          </Text>
        </View>
      </View>
      <View style={styles.center}>
        <View style={[styles.badge, { backgroundColor: c.brandLight }]}>
          <Text variant="small" color={c.brandOnLight}>
            {trainer ? t.mobile.trainerModeBadge : t.mobile.memberModeBadge}
          </Text>
        </View>
        <Text variant="title" style={styles.text}>
          {trainer ? t.mobile.switchedTrainer : t.mobile.switchedMember}
        </Text>
        <Text tone="secondary" style={styles.text}>
          {trainer ? fill(t.mobile.switchedTrainerLead, { name }) : t.mobile.switchedMemberLead}
        </Text>
      </View>
      <View style={[styles.card, { backgroundColor: c.card, borderColor: c.line }]}>
        {points.map((p, i) => (
          <View key={p} style={[styles.point, i > 0 ? { borderTopWidth: 1, borderTopColor: c.line } : null]}>
            <View style={[styles.tick, { backgroundColor: c.brand }]}>
              <Icon name="check" size={13} color="#FFFFFF" strokeWidth={3} />
            </View>
            <Text variant="label" style={styles.fill}>
              {p}
            </Text>
          </View>
        ))}
      </View>
      <Button
        label={trainer ? t.mobile.goTrainerHome : t.mobile.goMemberHome}
        size="lg"
        onPress={() => {
          // Clear profile / mode switch from the stack: the new tab bar is the new home.
          if (router.canDismiss()) router.dismissAll();
          router.replace(trainer ? "/trainer" : "/");
        }}
      />
      <Button
        label={trainer ? t.mobile.undoToMember : t.mobile.undoToTrainer}
        variant="secondary"
        size="lg"
        onPress={() => {
          setMode(previous.current);
          if (router.canGoBack()) router.back();
          else router.replace("/profile");
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  marks: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 14, paddingTop: 24 },
  mark: { alignItems: "center", gap: 6 },
  dim: { opacity: 0.55 },
  center: { alignItems: "center", gap: 10 },
  text: { textAlign: "center", maxWidth: 320 },
  badge: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: radius.chip },
  card: { borderWidth: 1, borderRadius: radius.inner },
  point: { flexDirection: "row", gap: 12, padding: 14, alignItems: "flex-start" },
  tick: { width: 22, height: 22, borderRadius: 999, alignItems: "center", justifyContent: "center" },
});

export default function ModeSwitch() {
  return (
    <RequireAccount>
      <ModeSwitchScreen />
    </RequireAccount>
  );
}
