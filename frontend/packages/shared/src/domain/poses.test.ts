import { describe, expect, it } from "vitest";

import { lerpPose, matchMove, MOVES, parseCommand } from "./poses";

describe("stick-figure catalog", () => {
  it("every move has a narration line per pose and joints inside the box", () => {
    for (const m of MOVES) {
      expect(m.poses.length).toBeGreaterThan(1);
      expect(m.steps).toHaveLength(m.poses.length);
      for (const p of m.poses)
        for (const [x, y] of Object.values(p)) {
          expect(x).toBeGreaterThanOrEqual(0);
          expect(x).toBeLessThanOrEqual(100);
          expect(y).toBeGreaterThanOrEqual(0);
          expect(y).toBeLessThanOrEqual(140);
        }
    }
  });

  it("matches descriptions, preferring the longest keyword", () => {
    expect(matchMove("Warrior II animasyonu yap")?.key).toBe("warrior2");
    expect(matchMove("Squat tekniğini göster")?.key).toBe("squat");
    expect(matchMove("split squat göster")?.key).toBe("lunge");
    expect(matchMove("uçan halı")).toBeNull();
  });

  it("parses studio commands", () => {
    expect(parseCommand("biraz yavaşlat ve renkli yap")).toEqual({ speed: "slow", style: "color" });
    expect(parseCommand("sağ-sol ters çevir, sesli anlatımı kapat")).toMatchObject({ mirror: true });
    expect(parseCommand("sesli anlatım kapat")).toEqual({ narration: false });
  });

  it("interpolates halfway", () => {
    const [a, b] = MOVES[0]!.poses;
    expect(lerpPose(a!, b!, 0.5).kL).toEqual([(a!.kL[0] + b!.kL[0]) / 2, (a!.kL[1] + b!.kL[1]) / 2]);
  });
});
