import { fill } from "@forma/shared/i18n";
import type { CoachSlug } from "@forma/shared/tokens";
import { useRouter } from "expo-router";
import { Pressable, StyleSheet, View } from "react-native";
import Svg, { Circle, G, Text as SvgText } from "react-native-svg";

import { Button } from "../../src/components/Button";
import { CoachMark } from "../../src/components/CoachMark";
import { Icon } from "../../src/components/Icon";
import { Avatar } from "../../src/components/Placeholder";
import { StateScreen } from "../../src/components/StateScreen";
import { Screen } from "../../src/components/Surface";
import { Text } from "../../src/components/Text";
import { greetingKey, useAuth, useT } from "../../src/lib/auth";
import { coachName, dayColors, useToday, useWriteProgram } from "../../src/lib/training";
import { useUnread } from "../../src/lib/inbox";
import { color, fontFor, radius, useTheme } from "../../src/theme";

const WHITE = "#FFFFFF";
const LIME = color.lime[0];
const MINT = "#7FD1B5";

/** MobileHome ("Bugün"): greeting, the dark hero with today's workout, shortcuts and the week strip. */
export default function Today() {
  const t = useT();
  const { c, scheme } = useTheme();
  const router = useRouter();
  const { me } = useAuth();
  const today = useToday();
  const write = useWriteProgram();
  const unread = useUnread().data ?? 0;
  const now = new Date();
  const locale = me?.profile.locale === "en" ? "en-GB" : "tr-TR";
  const name = me?.user.display_name?.split(" ")[0] ?? "";
  // "Cuma, 11 Aralık" as in MobileHome (the tr locale alone puts the weekday last)
  const date = `${now.toLocaleDateString(locale, { weekday: "long" })}, ${now.toLocaleDateString(locale, { day: "numeric", month: "long" })}`;
  const days = t.training.weekdays.split("|");
  const equipCount = Object.keys(me?.profile.equipment ?? {}).length;

  const header = (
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

  if (today.isPending)
    return (
      <Screen>
        {header}
        <StateScreen kind="loading" compact />
      </Screen>
    );
  if (today.isError)
    return (
      <Screen>
        {header}
        <StateScreen kind="error" compact onAction={() => void today.refetch()} />
      </Screen>
    );
  const d = today.data;
  const coach = (d.coach ?? me?.profile.coach ?? "atlas") as CoachSlug;
  const session = d.session;

  return (
    <Screen>
      {header}
      {!d.has_program ? (
        <StateScreen
          kind="empty"
          compact
          title={t.training.noProgramTitle}
          body={t.training.noProgramBody}
          actionLabel={t.training.writeProgram}
          onAction={write.isPending ? undefined : () => write.mutate()}
        />
      ) : (
        <View style={[styles.hero, { backgroundColor: c.brandDark }]}>
          <View style={styles.heroTop}>
            <View style={styles.heroText}>
              <View style={styles.dayChip}>
                <Text variant="small" color={LIME} style={styles.strong}>
                  {fill(t.training.dayOf, { n: d.program_day, total: d.program_total })}
                </Text>
              </View>
              <Text variant="display" color={WHITE}>
                {session ? session.title : t.training.restDay}
              </Text>
              <Text variant="label" color="rgba(255,255,255,0.7)">
                {session
                  ? `${fill(t.training.minutes, { n: session.minutes })} · ${fill(t.training.moves, { n: session.items.length })}`
                  : t.training.restBody}
              </Text>
            </View>
            <Rings
              week={[d.week_done, d.week_planned]}
              program={[d.program_day, d.program_total]}
              streak={d.streak_days}
              label={fill(t.mobile.ringsLabel, {
                w: `${d.week_done}/${d.week_planned}`,
                p: `${d.program_day}/${d.program_total}`,
                s: d.streak_days,
              })}
              caption={t.mobile.streakShort}
            />
          </View>
          {session?.note ? (
            <Pressable
              onPress={() => router.push("/program-chat")}
              accessibilityRole="link"
              style={styles.note}
            >
              <CoachMark who={coach} size={32} />
              <View style={styles.fill}>
                <Text variant="small" color={LIME} style={styles.strong}>
                  {coachName(coach)}
                </Text>
                <Text variant="label" color="rgba(255,255,255,0.9)">
                  {session.note}
                </Text>
                <Text variant="small" color={LIME} style={styles.strong}>
                  {t.mobile.changeProgram} →
                </Text>
              </View>
            </Pressable>
          ) : null}
          {session && !session.done ? (
            <Button
              label={t.training.start}
              variant="lime"
              size="lg"
              icon="arrow"
              onPress={() => router.push(`/workout/${session.session_id}`)}
            />
          ) : session?.done ? (
            <Text variant="bodyStrong" color={LIME}>
              ✓ {t.training.doneToday}
            </Text>
          ) : null}
        </View>
      )}

      <Pressable
        onPress={() => router.push("/progress")}
        accessibilityRole="button"
        style={[styles.link, { backgroundColor: c.card, borderColor: c.line, borderWidth: 1 }]}
      >
        <View style={styles.fill}>
          <Text variant="bodyStrong">{t.mobile.progressCard}</Text>
          <Text variant="small" tone="secondary">
            {t.mobile.progressCardSub}
          </Text>
        </View>
        <Icon name="chevron" size={20} color={c.textSecondary} strokeWidth={2} />
      </Pressable>
      <Pressable
        onPress={() => router.push("/equipment")}
        accessibilityRole="button"
        style={[styles.link, { backgroundColor: dayColors("lower", scheme, c).bg }]}
      >
        <View style={styles.fill}>
          <Text variant="bodyStrong">{t.mobile.equipmentCard}</Text>
          <Text variant="small" color={dayColors("lower", scheme, c).text}>
            {fill(t.mobile.equipmentCardSub, { n: equipCount, coach: coachName(coach) })}
          </Text>
        </View>
        <Icon name="chevron" size={20} color={c.textSecondary} strokeWidth={2} />
      </Pressable>

      {d.has_program ? (
        <View accessibilityLabel={t.training.thisWeek} style={styles.week}>
          {d.week.map((w, i) => {
            const isToday = w.status === "today";
            const dc = dayColors(w.day_type, scheme, c);
            const label = `${days[i]} ${new Date(w.date).getDate()}, ${w.day_type === "rest" ? t.training.rest : w.title}`;
            return (
              <Pressable
                key={w.date}
                onPress={() => router.navigate("/program")}
                accessibilityRole="button"
                accessibilityLabel={label}
                accessibilityState={{ selected: isToday }}
                style={[
                  styles.day,
                  isToday
                    ? { backgroundColor: c.brandDark, borderColor: c.brandDark }
                    : { backgroundColor: dc.bg, borderColor: dc.accent + "55" },
                ]}
              >
                <Text variant="small" color={isToday ? "rgba(255,255,255,0.65)" : dc.text}>
                  {days[i]}
                </Text>
                <Text variant="bodyStrong" color={isToday ? WHITE : c.text}>
                  {new Date(w.date).getDate()}
                </Text>
                <View
                  style={[
                    styles.dot,
                    { backgroundColor: isToday ? LIME : w.status === "done" ? c.brand : dc.accent },
                  ]}
                />
              </Pressable>
            );
          })}
        </View>
      ) : null}
      <Text variant="small" tone="secondary">
        {t.medical}
      </Text>
    </Screen>
  );
}

/** Three activity rings: this week (lime), program (mint), streak of up to 30 days (white). */
function Rings({
  week,
  program,
  streak,
  label,
  caption,
}: {
  week: [number, number];
  program: [number, number];
  streak: number;
  label: string;
  caption: string;
}) {
  const ring = (r: number, part: number, stroke: string) => {
    const len = 2 * Math.PI * r;
    return (
      <>
        <Circle cx={75} cy={75} r={r} stroke={WHITE} strokeOpacity={0.1} strokeWidth={10} fill="none" />
        <Circle
          cx={75}
          cy={75}
          r={r}
          stroke={stroke}
          strokeWidth={10}
          fill="none"
          strokeLinecap="round"
          strokeDasharray={`${Math.max(0.001, Math.min(1, part)) * len} ${len}`}
        />
      </>
    );
  };
  return (
    <Svg width={124} height={124} viewBox="0 0 150 150" accessibilityRole="image" accessibilityLabel={label}>
      <G rotation={-90} origin="75, 75">
        {ring(62, week[1] ? week[0] / week[1] : 0, LIME)}
        {ring(47, program[1] ? program[0] / program[1] : 0, MINT)}
        {ring(32, Math.min(streak, 30) / 30, WHITE)}
      </G>
      <SvgText x={75} y={80} textAnchor="middle" fontSize={22} fontFamily={fontFor[600]} fill={WHITE}>
        {String(streak)}
      </SvgText>
      <SvgText
        x={75}
        y={93}
        textAnchor="middle"
        fontSize={8}
        fontFamily={fontFor[500]}
        fill={WHITE}
        fillOpacity={0.65}
      >
        {caption}
      </SvgText>
    </Svg>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  strong: { fontFamily: fontFor[600] },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  badge: { position: "absolute", top: 9, right: 9, width: 10, height: 10, borderRadius: 999 },
  bell: {
    width: 44,
    height: 44,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  hero: { borderRadius: 26, padding: 20, gap: 14, overflow: "hidden" },
  heroTop: { flexDirection: "row", alignItems: "center", gap: 8 },
  heroText: { flex: 1, gap: 8 },
  dayChip: {
    alignSelf: "flex-start",
    height: 26,
    paddingHorizontal: 10,
    borderRadius: radius.chip,
    backgroundColor: "rgba(255,255,255,0.09)",
    justifyContent: "center",
  },
  note: {
    flexDirection: "row",
    gap: 10,
    padding: 12,
    borderRadius: radius.inner,
    backgroundColor: "rgba(255,255,255,0.08)",
  },
  link: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: radius.inner,
    minHeight: 56,
  },
  week: { flexDirection: "row", gap: 4 },
  day: { flex: 1, alignItems: "center", gap: 4, paddingVertical: 8, borderRadius: 12, borderWidth: 1 },
  dot: { width: 6, height: 6, borderRadius: 999 },
});
