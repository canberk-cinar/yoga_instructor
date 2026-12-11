import type { CoachSlug } from "@forma/shared/tokens";
import { StyleSheet, View } from "react-native";
import Svg, { Circle, Path, Rect } from "react-native-svg";

import { markColors, useTheme } from "../theme";
import { Text } from "./Text";

/** The AI coaches' marks (same shapes as the web's CoachMark); people get their initial instead. */
export function CoachMark({
  who,
  size = 48,
  initials,
  label,
}: {
  who: CoachSlug | "human";
  size?: number;
  initials?: string;
  label?: string;
}) {
  const { c, scheme } = useTheme();
  if (who === "human") {
    return (
      <View
        accessible
        accessibilityRole="image"
        accessibilityLabel={label ?? initials}
        style={[styles.human, { width: size, height: size, backgroundColor: c.subtle }]}
      >
        <Text variant="bodyStrong" style={{ fontSize: Math.round(size * 0.38), lineHeight: size * 0.5 }}>
          {initials}
        </Text>
      </View>
    );
  }
  const m = markColors(scheme);
  const ink = c.text;
  return (
    <Svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      accessibilityRole="image"
      accessibilityLabel={label ?? who[0]!.toUpperCase() + who.slice(1)}
    >
      {who === "atlas" ? (
        <>
          <Circle cx={50} cy={50} r={50} fill={m.atlasFace} />
          <Circle cx={36} cy={46} r={5.5} fill="#fff" />
          <Circle cx={64} cy={46} r={5.5} fill="#fff" />
          <Path
            d="M35 62 Q50 76 65 62"
            fill="none"
            strokeWidth={5.5}
            strokeLinecap="round"
            stroke={m.atlasSmile}
          />
        </>
      ) : null}
      {who === "lina" ? (
        <>
          <Path d="M0 50 A50 50 0 0 1 100 50 V82 Q100 100 82 100 H18 Q0 100 0 82 Z" fill={m.lina} />
          {["M28 48 Q35 41 42 48", "M58 48 Q65 41 72 48", "M39 65 Q50 72 61 65"].map((d) => (
            <Path key={d} d={d} fill="none" strokeWidth={5} strokeLinecap="round" stroke={ink} />
          ))}
        </>
      ) : null}
      {who === "tempo" ? (
        <>
          <Rect x={6} y={6} width={88} height={88} rx={30} transform="rotate(14 50 50)" fill={m.tempo} />
          <Circle cx={37} cy={45} r={5.5} fill={ink} />
          <Circle cx={63} cy={45} r={5.5} fill={ink} />
          <Path d="M34 60 Q50 80 66 60 Z" fill={ink} />
        </>
      ) : null}
      {who === "nova" ? (
        <>
          {[
            [30, 30],
            [70, 30],
            [30, 70],
            [70, 70],
          ].map(([cx, cy]) => (
            <Circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={30} fill={m.nova} />
          ))}
          <Rect x={20} y={20} width={60} height={60} fill={m.nova} />
          <Circle cx={38} cy={46} r={5} fill={ink} />
          <Circle cx={62} cy={46} r={5} fill={ink} />
          <Path d="M38 62 Q50 70 62 62" fill="none" strokeWidth={5} strokeLinecap="round" stroke={ink} />
        </>
      ) : null}
    </Svg>
  );
}

const styles = StyleSheet.create({
  human: { borderRadius: 999, alignItems: "center", justifyContent: "center" },
});
