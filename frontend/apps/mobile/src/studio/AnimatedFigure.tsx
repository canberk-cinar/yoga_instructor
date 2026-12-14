/** Plays a move: tweens between its keyframes, or steps through them with "reduce motion" on. */
import { lerpPose, type Move, type Pose, SPEEDS } from "@forma/shared/poses";
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo } from "react-native";

import { StickFigure } from "../components/StickFigure";

export function AnimatedFigure({
  move,
  speed,
  look,
  mirror,
  playing,
  label,
  onStep,
}: {
  move: Move;
  speed: keyof typeof SPEEDS;
  look: "line" | "color" | "outline";
  mirror: boolean;
  playing: boolean;
  label: string;
  onStep: (index: number) => void;
}) {
  const [pose, setPose] = useState<Pose>(move.poses[0]!);
  const [reduced, setReduced] = useState(false);
  const report = useRef(onStep);
  useEffect(() => {
    report.current = onStep;
  });
  useEffect(() => {
    void Promise.resolve(AccessibilityInfo.isReduceMotionEnabled()).then((on) => setReduced(Boolean(on)));
  }, []);

  useEffect(() => {
    const per = SPEEDS[speed];
    const n = move.poses.length;
    let last = -1;
    const tell = (i: number) => {
      if (i === last) return;
      last = i;
      report.current(i);
    };
    if (!playing) {
      tell(0);
      return;
    }
    if (reduced) {
      let i = 0;
      let timer: ReturnType<typeof setTimeout>;
      const tick = () => {
        setPose(move.poses[i]!);
        tell(i);
        i = (i + 1) % n;
        timer = setTimeout(tick, per * 1.5);
      };
      tick();
      return () => clearTimeout(timer);
    }
    const start = Date.now();
    let raf = 0;
    const frame = () => {
      const total = ((Date.now() - start) / per) % n;
      const i = Math.floor(total);
      const t = total - i;
      const ease = t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      setPose(lerpPose(move.poses[i]!, move.poses[(i + 1) % n]!, Math.min(1, ease * 1.4)));
      tell(i);
      raf = requestAnimationFrame(frame);
    };
    frame();
    return () => cancelAnimationFrame(raf);
  }, [move, speed, playing, reduced]);

  return (
    <StickFigure
      move={move}
      pose={playing ? pose : move.poses[0]}
      look={look}
      mirror={mirror}
      label={label}
    />
  );
}
