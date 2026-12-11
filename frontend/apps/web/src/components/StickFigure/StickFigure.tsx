import { lerpPose, type Move, type Pose, SPEEDS } from "@forma/shared/poses";
import { useEffect, useRef, useState } from "react";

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
const reduced = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Draws a move's keyframes as a stick figure; plays between them (or steps, with reduced motion). */
export function StickFigure({
  move,
  speed = "normal",
  style = "line",
  mirror = false,
  playing = true,
  label,
  onStep,
}: {
  move: Move;
  speed?: keyof typeof SPEEDS;
  style?: "line" | "color" | "outline";
  mirror?: boolean;
  playing?: boolean;
  label: string;
  onStep?: (index: number) => void;
}) {
  const [pose, setPose] = useState<Pose>(move.poses[0]!);
  const step = useRef(-1);
  const onStepRef = useRef(onStep);
  useEffect(() => {
    onStepRef.current = onStep;
  });

  useEffect(() => {
    let raf = 0;
    let timer = 0;
    const per = SPEEDS[speed];
    const n = move.poses.length;
    const report = (i: number) => {
      if (i !== step.current) {
        step.current = i;
        onStepRef.current?.(i);
      }
    };
    if (!playing) {
      report(0); // paused: the first pose is drawn directly (see `shown`)
      return;
    }
    if (reduced()) {
      let i = 0;
      const tick = () => {
        setPose(move.poses[i]!);
        report(i);
        i = (i + 1) % n;
        timer = window.setTimeout(tick, per * 1.5);
      };
      tick();
      return () => clearTimeout(timer);
    }
    const start = performance.now();
    const frame = (now: number) => {
      // rAF timestamps can be slightly earlier than `start` (frame start time): clamp at zero
      const total = (Math.max(0, now - start) / per) % n;
      const i = Math.floor(total);
      const t = total - i;
      const ease = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      setPose(lerpPose(move.poses[i]!, move.poses[(i + 1) % n]!, Math.min(1, ease * 1.4)));
      report(i);
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [move, speed, playing]);

  const shown = playing ? pose : move.poses[0]!;
  const stroke = style === "color" ? "var(--cat-health-accent)" : "var(--color-text)";
  const limb = (a: keyof Pose, b: keyof Pose, i: number) => {
    const color =
      style === "color"
        ? a.endsWith("L") || b.endsWith("L")
          ? "var(--cat-strength-accent)"
          : a.endsWith("R") || b.endsWith("R")
            ? "var(--cat-cardio-accent)"
            : stroke
        : stroke;
    return (
      <line
        key={i}
        x1={shown[a][0]}
        y1={shown[a][1]}
        x2={shown[b][0]}
        y2={shown[b][1]}
        stroke={color}
        strokeWidth={style === "outline" ? 7 : 4}
        strokeLinecap="round"
        fill="none"
        opacity={style === "outline" ? 0.25 : 1}
      />
    );
  };
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox="0 0 100 140"
      style={{ width: "100%", height: "100%", maxHeight: 420 }}
    >
      <g transform={mirror ? "translate(100 0) scale(-1 1)" : undefined}>
        <line x1="4" y1="132" x2="96" y2="132" stroke="var(--color-line)" strokeWidth="1.5" />
        {BONES.map(([a, b], i) => limb(a, b, i))}
        {style === "outline" &&
          BONES.map(([a, b], i) => (
            <line
              key={`o${i}`}
              x1={shown[a][0]}
              y1={shown[a][1]}
              x2={shown[b][0]}
              y2={shown[b][1]}
              stroke={stroke}
              strokeWidth="2"
              strokeLinecap="round"
            />
          ))}
        <circle
          cx={shown.h[0]}
          cy={shown.h[1]}
          r="7"
          fill={style === "color" ? "var(--cat-health-accent)" : "none"}
          stroke={stroke}
          strokeWidth="3"
        />
        {(["p", "kL", "kR"] as const).map((j) => (
          <circle key={j} cx={shown[j][0]} cy={shown[j][1]} r="2.5" fill="var(--cat-health-accent)" />
        ))}
      </g>
    </svg>
  );
}
