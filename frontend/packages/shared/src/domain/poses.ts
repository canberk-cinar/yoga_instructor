/**
 * Stick-figure animation catalog (W9a): keyframes per movement, drawn by the apps.
 * Joints in a 100 × 140 box: h head, n neck, p pelvis, e elbows, w hands, k knees, f feet (L/R).
 * Rule-based on purpose: the figure always shows the intended technique (no generated video).
 */
export type Point = [number, number];
export interface Pose {
  h: Point;
  n: Point;
  p: Point;
  eL: Point;
  eR: Point;
  wL: Point;
  wR: Point;
  kL: Point;
  kR: Point;
  fL: Point;
  fR: Point;
}
export interface Move {
  key: string;
  name: string;
  category: string;
  keywords: string[];
  poses: Pose[];
  steps: string[]; // one narration line per pose
}

const P = (
  h: Point,
  n: Point,
  p: Point,
  eL: Point,
  eR: Point,
  wL: Point,
  wR: Point,
  kL: Point,
  kR: Point,
  fL: Point,
  fR: Point,
): Pose => ({ h, n, p, eL, eR, wL, wR, kL, kR, fL, fR });

const STAND = P(
  [50, 20],
  [50, 32],
  [50, 75],
  [44, 52],
  [56, 52],
  [43, 72],
  [57, 72],
  [46, 102],
  [54, 102],
  [45, 130],
  [55, 130],
);

export const MOVES: Move[] = [
  {
    key: "warrior2",
    name: "Warrior II",
    category: "Yoga · ayakta duruş",
    keywords: ["warrior ii", "warrior 2", "savaşçı", "virabhadrasana"],
    poses: [
      STAND,
      P(
        [50, 20],
        [50, 32],
        [50, 75],
        [44, 52],
        [56, 52],
        [43, 72],
        [57, 72],
        [38, 102],
        [62, 102],
        [25, 130],
        [75, 130],
      ),
      P(
        [50, 23],
        [50, 35],
        [50, 84],
        [30, 35],
        [70, 35],
        [12, 35],
        [88, 35],
        [27, 107],
        [67, 107],
        [20, 130],
        [84, 130],
      ),
    ],
    steps: [
      "Ayakta dik dur, nefesini al.",
      "Bacaklarını geniş aç, ayak tabanları yere bassın.",
      "Ön dizini bük, kollarını omuz hizasında uzat.",
    ],
  },
  {
    key: "squat",
    name: "Squat",
    category: "Kuvvet · alt vücut",
    keywords: ["squat", "çömel", "skuat"],
    poses: [
      STAND,
      P(
        [50, 30],
        [50, 42],
        [50, 86],
        [42, 58],
        [58, 58],
        [40, 66],
        [60, 66],
        [38, 104],
        [62, 104],
        [42, 130],
        [58, 130],
      ),
      P(
        [50, 42],
        [50, 54],
        [50, 98],
        [40, 66],
        [60, 66],
        [38, 70],
        [62, 70],
        [34, 106],
        [66, 106],
        [42, 130],
        [58, 130],
      ),
    ],
    steps: [
      "Ayaklar omuz genişliğinde, göğüs dik.",
      "Kalçayı geriye ve aşağı gönder, dizler parmak yönünde.",
      "Uyluklar yere paralel olana dek in, topuklardan it ve kalk.",
    ],
  },
  {
    key: "jumping_jack",
    name: "Jumping jack",
    category: "Kondisyon · ısınma",
    keywords: ["jumping jack", "zıplama", "kol bacak açma"],
    poses: [
      STAND,
      P(
        [50, 18],
        [50, 30],
        [50, 73],
        [38, 22],
        [62, 22],
        [34, 8],
        [66, 8],
        [40, 100],
        [60, 100],
        [33, 128],
        [67, 128],
      ),
    ],
    steps: ["Ayaklar bitişik, kollar yanda.", "Zıplayarak bacakları aç, kolları baş üstünde birleştir."],
  },
  {
    key: "press",
    name: "Omuz pres",
    category: "Kuvvet · üst vücut",
    keywords: ["press", "pres", "omuz pres", "kol kaldır"],
    poses: [
      P(
        [50, 20],
        [50, 32],
        [50, 75],
        [38, 40],
        [62, 40],
        [38, 30],
        [62, 30],
        [46, 102],
        [54, 102],
        [45, 130],
        [55, 130],
      ),
      P(
        [50, 20],
        [50, 32],
        [50, 75],
        [42, 18],
        [58, 18],
        [44, 4],
        [56, 4],
        [46, 102],
        [54, 102],
        [45, 130],
        [55, 130],
      ),
    ],
    steps: ["Eller omuz hizasında, karın sıkı.", "Kolları baş üstüne it, beli boşaltma."],
  },
  {
    key: "side_bend",
    name: "Yan esneme",
    category: "Mobilite · gövde",
    keywords: ["yan esneme", "side bend", "yan eğilme"],
    poses: [
      P(
        [50, 20],
        [50, 32],
        [50, 75],
        [44, 52],
        [56, 52],
        [43, 72],
        [57, 72],
        [46, 102],
        [54, 102],
        [45, 130],
        [55, 130],
      ),
      P(
        [58, 22],
        [56, 34],
        [50, 75],
        [44, 52],
        [66, 18],
        [43, 72],
        [70, 4],
        [46, 102],
        [54, 102],
        [45, 130],
        [55, 130],
      ),
      P(
        [42, 22],
        [44, 34],
        [50, 75],
        [34, 18],
        [56, 52],
        [30, 4],
        [57, 72],
        [46, 102],
        [54, 102],
        [45, 130],
        [55, 130],
      ),
    ],
    steps: [
      "Ayakta dik dur.",
      "Sol kolu yukarı uzat, sağa doğru esne.",
      "Taraf değiştir: sağ kol yukarı, sola esne.",
    ],
  },
  {
    key: "bridge",
    name: "Köprü (glute bridge)",
    category: "Kuvvet · kalça",
    keywords: ["köprü", "bridge", "glute bridge", "kalça kaldırma"],
    poses: [
      P(
        [12, 118],
        [22, 118],
        [52, 118],
        [32, 124],
        [36, 124],
        [44, 128],
        [48, 128],
        [70, 100],
        [72, 100],
        [80, 128],
        [82, 128],
      ),
      P(
        [12, 118],
        [22, 116],
        [52, 100],
        [32, 124],
        [36, 124],
        [44, 128],
        [48, 128],
        [70, 96],
        [72, 96],
        [80, 128],
        [82, 128],
      ),
    ],
    steps: [
      "Sırtüstü yat, dizler bükülü, ayaklar kalça genişliğinde.",
      "Kalçayı sık, omuzdan dize düz bir çizgi oluşana dek kaldır.",
    ],
  },
  {
    key: "pushup",
    name: "Şınav",
    category: "Kuvvet · üst vücut",
    keywords: ["şınav", "push-up", "pushup", "push up", "chaturanga"],
    poses: [
      P(
        [18, 88],
        [26, 92],
        [58, 100],
        [27, 105],
        [29, 105],
        [28, 118],
        [30, 118],
        [74, 108],
        [76, 108],
        [92, 118],
        [94, 118],
      ),
      P(
        [18, 104],
        [26, 106],
        [58, 109],
        [36, 108],
        [38, 108],
        [28, 118],
        [30, 118],
        [74, 112],
        [76, 112],
        [92, 118],
        [94, 118],
      ),
    ],
    steps: ["Eller omuz altında, vücut tek çizgi.", "Dirsekleri geriye bük, göğsü yere yaklaştır, sonra it."],
  },
  {
    key: "lunge",
    name: "Lunge",
    category: "Kuvvet · alt vücut",
    keywords: ["lunge", "hamle", "split squat", "crescent"],
    poses: [
      STAND,
      P(
        [50, 34],
        [50, 46],
        [50, 90],
        [44, 64],
        [56, 64],
        [43, 84],
        [57, 84],
        [36, 110],
        [60, 116],
        [30, 130],
        [72, 130],
      ),
    ],
    steps: [
      "Ayakta dik dur, eller belde.",
      "Bir adım öne at, iki dizini de bük; ön diz bileğin üstünde kalsın.",
    ],
  },
];

export const SPEEDS = { slow: 1600, normal: 1000, fast: 650 } as const;

/** Turkish lower-casing turns "I" into dotless "ı" ("WARRIOR II" → "warrıor ıı"); English move names
 * would then never match. Both sides are folded the same way. */
const fold = (s: string) => s.toLocaleLowerCase("tr").replace(/ı/g, "i");

/** Picks a move from a description ("Warrior II animasyonu yap", "squat tekniğini göster"). */
export function matchMove(text: string): Move | null {
  const low = fold(text);
  let best: Move | null = null;
  let bestLen = 0;
  for (const m of MOVES)
    for (const k of m.keywords)
      if (low.includes(fold(k)) && k.length > bestLen) {
        best = m;
        bestLen = k.length;
      }
  return best;
}

/** Studio commands in Turkish: "yavaşlat", "hızlandır", "renkli yap", "ayna", "sesli anlatım kapat"… */
export function parseCommand(text: string): Partial<{
  speed: "slow" | "normal" | "fast";
  style: "line" | "color" | "outline";
  mirror: boolean;
  narration: boolean;
}> {
  const low = text.toLocaleLowerCase("tr");
  const out: ReturnType<typeof parseCommand> = {};
  if (/yavaş/.test(low)) out.speed = "slow";
  else if (/hızlan|hızlı/.test(low)) out.speed = "fast";
  else if (/normal hız/.test(low)) out.speed = "normal";
  if (/renk/.test(low)) out.style = "color";
  else if (/kontur|outline|dış hat/.test(low)) out.style = "outline";
  else if (/çizgi|sade/.test(low)) out.style = "line";
  if (/ayna|ters çevir|sağ-sol|sağ sol/.test(low)) out.mirror = true;
  if (/sesli anlatım (kapat|kaldır)|sessiz/.test(low)) out.narration = false;
  else if (/sesli anlatım|seslendir/.test(low)) out.narration = true;
  return out;
}

/** Linear interpolation between two poses (t in 0..1). */
export function lerpPose(a: Pose, b: Pose, t: number): Pose {
  const out = {} as Pose;
  for (const k of Object.keys(a) as (keyof Pose)[])
    out[k] = [a[k][0] + (b[k][0] - a[k][0]) * t, a[k][1] + (b[k][1] - a[k][1]) * t];
  return out;
}
