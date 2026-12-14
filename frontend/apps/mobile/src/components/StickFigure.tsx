import type { Move, Pose } from "@forma/shared/poses";
import Svg, { Circle, G, Line } from "react-native-svg";

import { category } from "@forma/shared/tokens";

import { useTheme } from "../theme";

const BONES: [keyof Pose, keyof Pose][] = [
  ["n", "p"],
  ["n", "eL"],
  ["eL", "wL"],
  ["n", "eR"],
  ["eR", "wR"],
  ["p", "kL"],
  ["kL", "fL"],
  ["p", "kR"],
  ["kR", "fR"],
];

/**
 * A move as a stick figure (the shared W9 pose catalog): keyframe `step`, or an in-between `pose`
 * while the animation studio plays it.
 */
export function StickFigure({
  move,
  step = 0,
  pose: tween,
  look = "line",
  mirror = false,
  label,
}: {
  move: Move;
  step?: number;
  pose?: Pose;
  look?: "line" | "color" | "outline";
  mirror?: boolean;
  label: string;
}) {
  const { c } = useTheme();
  const pose = tween ?? move.poses[Math.min(step, move.poses.length - 1)]!;
  const joint = category.health.accent;
  const color = look === "color";
  const stroke = color ? joint : c.text;
  const side = (a: keyof Pose, b: keyof Pose) => {
    if (!color) return c.text;
    if (a.endsWith("L") || b.endsWith("L")) return category.strength.accent;
    if (a.endsWith("R") || b.endsWith("R")) return category.cardio.accent;
    return stroke;
  };
  const line = (a: keyof Pose, b: keyof Pose, key: string, width: number, tint: string, opacity = 1) => (
    <Line
      key={key}
      x1={pose[a][0]}
      y1={pose[a][1]}
      x2={pose[b][0]}
      y2={pose[b][1]}
      stroke={tint}
      strokeWidth={width}
      strokeLinecap="round"
      opacity={opacity}
    />
  );
  return (
    <Svg viewBox="0 0 100 140" width="100%" height={190} accessibilityRole="image" accessibilityLabel={label}>
      <G transform={mirror ? "translate(100 0) scale(-1 1)" : undefined}>
        <Line x1={4} y1={132} x2={96} y2={132} stroke={c.line} strokeWidth={1.5} />
        {BONES.map(([a, b], i) =>
          line(a, b, `b${i}`, look === "outline" ? 7 : 4, side(a, b), look === "outline" ? 0.25 : 1),
        )}
        {look === "outline" ? BONES.map(([a, b], i) => line(a, b, `o${i}`, 2, stroke)) : null}
        <Circle
          cx={pose.h[0]}
          cy={pose.h[1]}
          r={7}
          fill={color ? joint : "none"}
          stroke={stroke}
          strokeWidth={3}
        />
        {(["p", "kL", "kR"] as const).map((j) => (
          <Circle key={j} cx={pose[j][0]} cy={pose[j][1]} r={2.5} fill={joint} />
        ))}
      </G>
    </Svg>
  );
}
