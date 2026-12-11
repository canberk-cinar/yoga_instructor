import { type Schemas, unwrap } from "@forma/shared/api";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import Svg, { Path } from "react-native-svg";

import { Button } from "../components/Button";
import { Notice } from "../components/Form";
import { Chip } from "../components/Surface";
import { Text } from "../components/Text";
import { api } from "../lib/api";
import { useT } from "../lib/auth";
import { radius, useTheme } from "../theme";

const REASONS = ["wrong", "unsafe", "unclear", "not_answered", "other"] as const;
const AREAS = [
  "neck",
  "shoulder",
  "wrist",
  "upper_back",
  "lower_back",
  "hip",
  "knee",
  "ankle",
  "other",
] as const;
const UP = "M7 11v9H4v-9zM7 11l4-7a2 2 0 0 1 3 2l-1 4h5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 16.8 20H7";
const DOWN = "M17 13V4h3v9zM17 13l-4 7a2 2 0 0 1-3-2l1-4H6a2 2 0 0 1-2-2.3l1.2-6A2 2 0 0 1 7.2 4H17";

/** Thumbs up / down (with a reason) and the discomfort report under a coach reply. */
export function Feedback({ turnId }: { turnId: string }) {
  const t = useT();
  const { c } = useTheme();
  const [vote, setVote] = useState<"up" | "down" | null>(null);
  const [reason, setReason] = useState<string | null>(null);
  const [reporting, setReporting] = useState(false);
  const [area, setArea] = useState<(typeof AREAS)[number] | null>(null);
  const [severity, setSeverity] = useState<"mild" | "severe" | null>(null);
  const [advice, setAdvice] = useState<string | null>(null);
  const [error, setError] = useState(false);

  const post = async (body: Schemas["FeedbackIn"]) => {
    setError(false);
    try {
      return await unwrap(api.POST("/api/v1/feedback", { body }));
    } catch {
      setError(true);
      return null;
    }
  };
  const rate = async (kind: "up" | "down", why: string | null = null) => {
    setVote(kind);
    setReason(why);
    await post({
      turn_id: turnId,
      kind,
      reason: why as Schemas["FeedbackIn"]["reason"],
      body_area: null,
      severity: null,
      language: "tr",
    });
  };
  const report = async () => {
    if (!area || !severity) return;
    const out = await post({
      turn_id: turnId,
      kind: "discomfort",
      reason: null,
      body_area: area,
      severity,
      language: "tr",
    });
    if (out) setAdvice(out.advice ?? t.chat.thanks);
  };

  const thumb = (kind: "up" | "down") => {
    const on = vote === kind;
    return (
      <Pressable
        onPress={() => void rate(kind)}
        accessibilityRole="button"
        accessibilityLabel={kind === "up" ? t.chat.helpful : t.chat.notHelpful}
        accessibilityState={{ selected: on }}
        style={[
          styles.icon,
          { borderColor: on ? c.brand : c.line, backgroundColor: on ? c.brandLight : c.card },
        ]}
      >
        <Svg
          width={18}
          height={18}
          viewBox="0 0 24 24"
          fill="none"
          stroke={on ? c.brandText : c.textSecondary}
          strokeWidth={1.9}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <Path d={kind === "up" ? UP : DOWN} />
        </Svg>
      </Pressable>
    );
  };

  const reasons = t.chat.reasons.split("|");
  const areas = t.chat.areas.split("|");
  return (
    <View style={styles.gap6}>
      <View style={styles.row}>
        {thumb("up")}
        {thumb("down")}
        <Pressable
          onPress={() => setReporting(!reporting)}
          accessibilityRole="button"
          accessibilityState={{ expanded: reporting }}
          style={[styles.report, { borderColor: c.line, backgroundColor: c.card }]}
        >
          <Text variant="small" tone="secondary">
            {t.chat.report}
          </Text>
        </Pressable>
        {vote ? (
          <Text variant="small" tone="secondary">
            {t.chat.thanks}
          </Text>
        ) : null}
      </View>
      {vote === "down" ? (
        <View style={styles.wrap} accessibilityLabel={t.chat.why}>
          {REASONS.map((k, i) => (
            <Chip key={k} label={reasons[i]!} selected={reason === k} onPress={() => void rate("down", k)} />
          ))}
        </View>
      ) : null}
      {reporting && !advice ? (
        <View style={[styles.box, { backgroundColor: c.subtle }]}>
          <Text variant="bodyStrong">{t.chat.reportTitle}</Text>
          <View style={styles.wrap}>
            {AREAS.map((k, i) => (
              <Chip key={k} label={areas[i]!} selected={area === k} onPress={() => setArea(k)} />
            ))}
          </View>
          <Text variant="bodyStrong">{t.chat.severity}</Text>
          <View style={styles.wrap}>
            <Chip label={t.chat.mild} selected={severity === "mild"} onPress={() => setSeverity("mild")} />
            <Chip
              label={t.chat.severe}
              selected={severity === "severe"}
              onPress={() => setSeverity("severe")}
            />
          </View>
          <Button label={t.chat.submitReport} disabled={!area || !severity} onPress={() => void report()} />
        </View>
      ) : null}
      {advice ? <Notice>{advice}</Notice> : null}
      {error ? <Notice>{t.states.errorBody}</Notice> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  gap6: { gap: 6 },
  row: { flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  icon: {
    width: 40,
    height: 40,
    borderRadius: 10,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  report: {
    minHeight: 40,
    paddingHorizontal: 12,
    borderRadius: 10,
    borderWidth: 1,
    justifyContent: "center",
  },
  box: { padding: 12, borderRadius: radius.inner, gap: 8 },
});
