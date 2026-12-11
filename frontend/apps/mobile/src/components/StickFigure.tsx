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
 * One keyframe of a move as a stick figure (the shared W9 pose catalog). The phone shows the poses
 * step by step from the phase tabs instead of animating, which also respects reduced motion.
 */
export function StickFigure({ move, step, label }: { move: Move; step: number; label: string }) {
  const { c } = useTheme();
  const pose = move.poses[Math.min(step, move.poses.length - 1)]!;
  const joint = category.health.accent;
  return (
    <Svg viewBox="0 0 100 140" width="100%" height={190} accessibilityRole="image" accessibilityLabel={label}>
      <G>
        <Line x1={4} y1={132} x2={96} y2={132} stroke={c.line} strokeWidth={1.5} />
        {BONES.map(([a, b], i) => (
          <Line
            key={i}
            x1={pose[a][0]}
            y1={pose[a][1]}
            x2={pose[b][0]}
            y2={pose[b][1]}
            stroke={c.text}
            strokeWidth={4}
            strokeLinecap="round"
          />
        ))}
        <Circle cx={pose.h[0]} cy={pose.h[1]} r={7} fill="none" stroke={c.text} strokeWidth={3} />
        {(["p", "kL", "kR"] as const).map((j) => (
          <Circle key={j} cx={pose[j][0]} cy={pose[j][1]} r={2.5} fill={joint} />
        ))}
      </G>
    </Svg>
  );
}
