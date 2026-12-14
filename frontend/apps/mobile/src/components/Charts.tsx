/** The two charts of the progress screen. Each is one image with all its values as the label. */
import { useState } from "react";
import { StyleSheet, View } from "react-native";
import Svg, { Circle, Polyline } from "react-native-svg";

import { category } from "@forma/shared/tokens";

import { useTheme } from "../theme";
import { Text } from "./Text";

export interface Point {
  label: string;
  value: number;
  /** Short text above a bar. */
  short: string;
  /** Full value, read by screen readers. */
  display: string;
}

const describe = (title: string, points: Point[]) =>
  `${title}: ${points.map((p) => `${p.label} ${p.display}`).join(", ")}`;

export function BarChart({ title, points }: { title: string; points: Point[] }) {
  const { c, scheme } = useTheme();
  const max = Math.max(...points.map((p) => p.value), 1);
  const soft = scheme === "dark" ? category.strength.bg[1] : "#F7C79B";
  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={describe(title, points)}
      style={styles.bars}
    >
      {points.map((p, i) => (
        <View key={p.label} style={styles.column}>
          <Text variant="small" tone="secondary" numberOfLines={1}>
            {p.short}
          </Text>
          <View
            style={[
              styles.bar,
              {
                height: Math.max(3, Math.round((p.value / max) * 92)),
                backgroundColor:
                  p.value === 0 ? c.line : i === points.length - 1 ? category.strength.accent : soft,
              },
            ]}
          />
          {/* Day over month: eight bars leave no room for "26 Eki" on one line. */}
          <Text variant="small" tone="secondary" style={styles.axis}>
            {p.label.replace(" ", "\n")}
          </Text>
        </View>
      ))}
    </View>
  );
}

const HEIGHT = 130;
const PAD = 6;

export function LineChart({ title, points }: { title: string; points: Point[] }) {
  const { c } = useTheme();
  const [width, setWidth] = useState(300);
  const values = points.map((p) => p.value);
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const xy = values.map((v, i) => ({
    x: points.length === 1 ? width / 2 : PAD + (i / (points.length - 1)) * (width - PAD * 2),
    y: PAD + (1 - (v - min) / span) * (HEIGHT - PAD * 2),
  }));
  const last = xy.at(-1);
  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={describe(title, points)}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
    >
      <Svg width={width} height={HEIGHT}>
        <Polyline
          points={xy.map((p) => `${p.x},${p.y}`).join(" ")}
          fill="none"
          stroke={c.brand}
          strokeWidth={3}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {last ? <Circle cx={last.x} cy={last.y} r={5} fill={c.brand} /> : null}
      </Svg>
    </View>
  );
}

const styles = StyleSheet.create({
  bars: { flexDirection: "row", alignItems: "flex-end", gap: 6 },
  column: { flex: 1, alignItems: "center", gap: 6 },
  axis: { textAlign: "center" },
  bar: { width: "100%", borderTopLeftRadius: 8, borderTopRightRadius: 8, borderRadius: 4 },
});
