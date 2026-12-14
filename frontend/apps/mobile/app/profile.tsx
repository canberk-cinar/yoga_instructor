import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";

import { Button } from "../src/components/Button";
import { CoachMark } from "../src/components/CoachMark";
import { Icon } from "../src/components/Icon";
import { MenuList } from "../src/components/MenuList";
import { Header, Screen } from "../src/components/Surface";
import { Text } from "../src/components/Text";
import { type Mode, useAuth, useT } from "../src/lib/auth";
import { radius, useTheme } from "../src/theme";
import { RequireAccount } from "../src/components/RequireAccount";

/** MobileProfile: who you are, the profiles on the account (member / trainer) and the account menu. */
function ProfileScreen() {
  const t = useT();
  const { c } = useTheme();
  const router = useRouter();
  const { me, mode, canTrain, logout } = useAuth();
  const [picked, setPicked] = useState<Mode>(canTrain && mode === "member" ? "trainer" : mode);
  if (!me) return null;
  const name = me.user.display_name || me.user.email;
  const initial = name.slice(0, 1).toLocaleUpperCase("tr");
  const soon = (title: string) => () => router.push({ pathname: "/soon", params: { title } });

  const profiles: Array<{ id: Mode; title: string; role: string; sub: string; mark: CoachSlug | "human" }> = [
    {
      id: "member",
      title: name,
      role: t.mobile.memberProfile,
      sub: t.mobile.memberProfileSub,
      mark: (me.profile.coach as CoachSlug | null) ?? "atlas",
    },
    ...(canTrain
      ? [
          {
            id: "trainer" as const,
            title: name,
            role: t.mobile.trainerProfile,
            sub: t.mobile.trainerProfileSub,
            mark: "human" as const,
          },
        ]
      : []),
  ];

  return (
    <Screen padded={false} scroll={false}>
      <Header title={t.mobile.profileTitle} onBack={() => router.back()} backLabel={t.mobile.back} />
      <Screen edges={["bottom"]}>
        <View style={styles.who}>
          <View style={[styles.avatar, { backgroundColor: c.subtle }]}>
            <Text variant="title">{initial}</Text>
          </View>
          <View style={styles.fill}>
            <Text variant="h2">{name}</Text>
            <Text variant="label" tone="secondary">
              {fill(t.mobile.planLine, { plan: me.plan.name })}
            </Text>
          </View>
        </View>

        <View style={styles.gap2}>
          <Text variant="h3">{t.mobile.profilesTitle}</Text>
          <Text variant="label" tone="secondary">
            {t.settings.modeLead}
          </Text>
        </View>
        <View accessibilityRole="radiogroup" accessibilityLabel={t.mobile.pickProfile} style={styles.gap10}>
          {profiles.map((p) => {
            const on = picked === p.id;
            return (
              <Pressable
                key={p.id}
                onPress={() => setPicked(p.id)}
                accessibilityRole="radio"
                accessibilityState={{ checked: on }}
                accessibilityLabel={`${p.title}, ${p.role}${p.id === mode ? `, ${t.mobile.active}` : ""}`}
                style={[
                  styles.profile,
                  on
                    ? { borderWidth: 2, borderColor: c.brand, backgroundColor: c.brandLight }
                    : { borderWidth: 1, borderColor: c.line, backgroundColor: c.card },
                ]}
              >
                <CoachMark who={p.mark} size={48} initials={initial} label={p.role} />
                <View style={styles.fill}>
                  <Text variant="bodyStrong">{p.title}</Text>
                  <Text variant="label" tone="body">
                    {p.role}
                  </Text>
                  <Text variant="small" tone="secondary">
                    {p.sub}
                  </Text>
                </View>
                <View style={styles.right}>
                  {p.id === mode ? (
                    <View style={[styles.active, { backgroundColor: c.inverse }]}>
                      <Text variant="small" color={c.onInverse}>
                        {t.mobile.active}
                      </Text>
                    </View>
                  ) : null}
                  <View
                    style={[
                      styles.ring,
                      on ? { backgroundColor: c.brand, borderColor: c.brand } : { borderColor: c.lineMuted },
                    ]}
                  >
                    {on ? <Icon name="check" size={13} color="#FFFFFF" strokeWidth={3} /> : null}
                  </View>
                </View>
              </Pressable>
            );
          })}
        </View>

        {canTrain ? null : (
          <View style={[styles.dashed, { borderColor: c.lineMuted }]}>
            <Text variant="bodyStrong">{t.mobile.becomeTrainer}</Text>
            <Text variant="label" tone="secondary">
              {me.trainer.status === "pending"
                ? t.mobile.trainerPending
                : me.trainer.status === "rejected"
                  ? [t.trainer.rejectedTitle, me.trainer.reason].filter(Boolean).join(": ")
                  : t.mobile.becomeTrainerNote}
            </Text>
            {me.trainer.status === "pending" ? null : (
              <Button
                label={me.trainer.status === "rejected" ? t.trainer.reapply : t.trainer.startCta}
                variant="secondary"
                onPress={() => router.push("/apply")}
              />
            )}
          </View>
        )}

        {picked === mode ? (
          canTrain ? (
            <Button label={t.mobile.alreadyHere} disabled size="lg" />
          ) : null
        ) : (
          <>
            <View style={[styles.info, { backgroundColor: c.brandLight }]}>
              <View style={[styles.i, { backgroundColor: c.brand }]}>
                <Text variant="small" color="#FFFFFF">
                  i
                </Text>
              </View>
              <Text variant="label" color={c.brandOnLight} style={styles.fill}>
                {picked === "trainer" ? t.mobile.toTrainerInfo : t.mobile.toMemberInfo}
              </Text>
            </View>
            <Button
              label={picked === "trainer" ? t.mobile.toTrainer : t.mobile.toMember}
              size="lg"
              onPress={() => router.push({ pathname: "/mode-switch", params: { to: picked } })}
            />
          </>
        )}

        <MenuList
          items={[
            { label: t.mobile.menuNotifications, onPress: () => router.push("/notifications") },
            { label: t.inbox.tabMsgs, onPress: () => router.push("/messages") },
            { label: t.booking.myBookings, onPress: () => router.push("/bookings") },
            { label: t.mobile.menuSettings, onPress: () => router.push("/settings") },
            { label: t.mobile.menuSubscription, onPress: () => router.push("/premium") },
            { label: t.shortsConsent.title, onPress: () => router.push("/video-consents") },
            { label: t.mobile.menuHelp, onPress: soon(t.mobile.menuHelp) },
          ]}
        />
        <Button
          label={t.mobile.signOut}
          variant="ghost"
          onPress={async () => {
            await logout();
            router.replace("/welcome");
          }}
        />
      </Screen>
    </Screen>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  gap2: { gap: 2 },
  gap10: { gap: 10 },
  who: { flexDirection: "row", alignItems: "center", gap: 14 },
  avatar: { width: 64, height: 64, borderRadius: 999, alignItems: "center", justifyContent: "center" },
  profile: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, borderRadius: radius.inner },
  right: { alignItems: "flex-end", gap: 6 },
  active: { paddingHorizontal: 9, paddingVertical: 2, borderRadius: radius.chip },
  ring: {
    width: 22,
    height: 22,
    borderRadius: 999,
    borderWidth: 2,
    alignItems: "center",
    justifyContent: "center",
  },
  dashed: { borderWidth: 1, borderStyle: "dashed", borderRadius: 14, padding: 14, gap: 4 },
  info: { flexDirection: "row", gap: 10, padding: 14, borderRadius: 14 },
  i: { width: 22, height: 22, borderRadius: 999, alignItems: "center", justifyContent: "center" },
});

export default function Profile() {
  return (
    <RequireAccount>
      <ProfileScreen />
    </RequireAccount>
  );
}
