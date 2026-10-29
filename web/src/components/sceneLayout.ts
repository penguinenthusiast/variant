// Geometry for the home page's sorting scene (canvas Home v2.2). Pure function of scroll progress and
// the stage's reference size, so the same composition renders at any window size, scaled to fit.
import type { Explanation, Row, Scene } from "../api/client";

export type Ref = { w: number; h: number };
export const REFS: Ref[] = [{ w: 1000, h: 700 }, { w: 900, h: 460 }, { w: 400, h: 760 }];

/** Pick a composition by the shape of the space, then scale it to fit. */
export function pickRef(aw: number, ah: number): { ref: Ref; scale: number } {
  const ar = aw / Math.max(1, ah);
  const ref = ar < 0.95 ? REFS[2] : ah < 540 && ar > 1.6 ? REFS[1] : REFS[0];
  return { ref, scale: Math.min(1.15, aw / ref.w, ah / ref.h) };
}

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const mix = (a: number, b: number, t: number) => a + (b - a) * t;

export type DotView = { x: number; y: number; size: number; color: string; opacity: number };
export type ChipView = {
  key: string; label: string; x: number; y: number; scale: number; z: number;
  tone: "neutral" | "exact" | "broader" | "conflict" | "na" | "spot"; shadow: string; flare: boolean;
};
export type LaneView = {
  key: string; label: string; count: number; x: number; y: number; w: number; h: number; opacity: number;
  note: string; noteOpacity: number; noteTone: "exact" | "conflict" | "muted";
};
export type PanelView = {
  key: string; title: string; cols: string; x: number; y: number; w: number; h: number; opacity: number; dy: number;
  rows: (Row & { opacity: number; dx: number })[]; verdict: string; verdictTone: "na" | "conflict";
  why: string; whyOpacity: number; titleIndent: number; full: boolean; rowH: number;
};
export type CardView = {
  x: number; y: number; w: number; h: number; opacity: number; content: number; pad: number;
  padRight: number; padBottom: number; fontSize: number; kicker: boolean; body: boolean; radius: number;
};
export type Frame = {
  P: number; narrow: boolean; compact: boolean; chipH: number; fsChip: number; padX: number;
  dots: DotView[]; chips: ChipView[]; lanes: LaneView[]; ghosts: { x: number; y: number; w: number; opacity: number }[];
  bracket: { x: number; y: number; w: number; opacity: number }; panels: PanelView[]; card: CardView;
  caseText: string; caseOk: boolean; ruler: { n: number; aa: string; state: "idle" | "read" | "cursor" | "hit" }[];
  showRuler: boolean; captions: { kicker: string; text: string; opacity: number; dy: number }[]; rail: number[];
};

export const CAPTIONS: [number, number, string, string][] = [
  [0, 0.15, "1 · Read", "The case is read against the reference protein, residue by residue."],
  [0.17, 0.29, "2 · Sort", "Every CIViC record is sorted by what it is actually about."],
  [0.31, 0.62, "3 · Set aside", "A level {level} record in lung cancer for this gene is about a different variant. Here is exactly why it does not apply."],
  [0.64, 0.82, "4 · Disagree", "Two records ask the same question and answer it differently. Here is how Variant knows."],
  [0.84, 1.0, "5 · Brief", "What remains becomes the brief: the exact evidence, everything else labelled."],
];

/** Fills the spotlight's level into a caption; the record's level comes from the data (F-2). */
export function captionText(text: string, level: string): string {
  return level ? text.replace("{level}", level) : text.replace("A level {level} record", "A record");
}

function rowsFor(ex: Explanation | null | undefined, full: boolean): Row[] {
  if (!ex) return [];
  if (full) return ex.rows;
  return ex.rows.filter((r) => r.mark === "≠").slice(0, 1);
}

export function frame(p: number, W: number, H: number, BH: number, scene: Scene): Frame {
  const seg = (a: number, b: number) => ease(clamp((p - a) / (b - a)));
  const narrow = W < 640, compact = H < 470;
  const P = narrow ? 14 : 24, G = narrow ? 10 : 16, IP = narrow ? 10 : 14;
  const fsChip = narrow ? 11 : 12, charW = fsChip * 0.6, padX = narrow ? 7 : 9, chipH = 28, chipGap = 8;
  const headH = 26, noteH = 14;
  const chipW = (label: string) => Math.ceil(label.length * charW + 2 * padX + 3);

  const cloudTop = P + BH + (compact ? 12 : 20);
  const laneInner = IP + headH + 10 + chipH + 6 + noteH + 10;
  const wellTop = Math.round(Math.min(H - P - laneInner - (compact ? 30 : 56) - IP,
    Math.max(H * (compact ? 0.42 : 0.46), cloudTop + (compact ? 78 : 120))));
  const wellH = H - P - wellTop;
  const chipY = wellTop + IP + headH + 10, noteY = chipY + chipH + 6, dotY = noteY + noteH + 10;
  const avail = W - 2 * P - 2 * G;
  const ratio = { exact: 0.24, broader: 0.33, na: 0.43 } as const;
  type K = keyof typeof ratio;
  const lx: Record<K, number> = { exact: P, broader: P + avail * ratio.exact + G, na: P + avail * (ratio.exact + ratio.broader) + 2 * G };
  const lw = (k: K) => avail * ratio[k];
  const fieldH = Math.max(24, wellTop - G - cloudTop - 8);

  const exactChips = scene.exact.slice(0, 2), conflictChips = scene.conflict.slice(0, 2);
  const short = (l: string) => l.split(" · ")[0].replace("EID ", "");
  const fits = (k: K, a: string, b?: string) => chipW(a) + (b ? chipGap + chipW(b) : 0) <= lw(k) - 2 * IP;
  const exL = exactChips.map((c) => c.label), cfL = conflictChips.map((c) => c.label);
  const exactLabels = fits("exact", exL[0] ?? "", exL[1]) ? exL : exL.map(short);
  const conflictLabels = fits("broader", cfL[0] ?? "", cfL[1]) ? cfL : cfL.map(short);
  const spotLong = scene.spotlight?.label ?? "";
  const spotLabel = fits("na", spotLong) ? spotLong : spotLong.split(" · ").slice(0, 2).join(" · ");
  const slot = (k: K, i: number, prev?: string): [number, number] => [lx[k] + IP + (i && prev ? chipW(prev) + chipGap : 0), chipY];

  const finale = seg(0.83, 0.9), content = seg(0.88, 0.93), dock = seg(0.86, 0.95);
  const spot = seg(0.3, 0.36), toNa = seg(0.57, 0.64), conflict = seg(0.64, 0.68);

  // Dots: the rest of the broader and set-aside records.
  const counts = { broader: Math.max(0, scene.counts.broader - conflictChips.length), na: Math.max(0, scene.counts.set_aside - (scene.spotlight ? 1 : 0)) };
  const pitch: Record<"broader" | "na", number> = { broader: 11, na: 11 };
  (["broader", "na"] as const).forEach((k) => {
    const aw = lw(k) - 2 * IP, ah = H - P - IP - dotY;
    pitch[k] = Math.max(4, Math.min(11, Math.floor(Math.sqrt((aw * ah) / Math.max(1, counts[k])))));
  });
  const kinds: ("broader" | "na")[] = [...Array(counts.broader).fill("broader"), ...Array(counts.na).fill("na")];
  const N = kinds.length, landed = { broader: 0, na: 0 }, fill = { broader: 0, na: 0 };
  const dots: DotView[] = kinds.map((kind, i) => {
    const h1 = ((i * 73) % 97) / 97, h2 = ((i * 41) % 89) / 89, rank = ((i * 37) % Math.max(1, N)) / Math.max(1, N - 1);
    const sx = P + 6 + h1 * (W - 2 * P - 12), sy = cloudTop + 4 + h2 * fieldH;
    const j = fill[kind]++, pt = pitch[kind];
    const cols = Math.max(3, Math.floor((lw(kind) - 2 * IP) / pt));
    const ex = lx[kind] + IP + (j % cols) * pt, ey = dotY + Math.floor(j / cols) * pt;
    const t0 = 0.17 + rank * 0.3, t = seg(t0, t0 + 0.09);
    if (t >= 1) landed[kind] += 1;
    return {
      x: mix(sx, ex, t), y: mix(sy, ey, t) - Math.sin(t * Math.PI) * 34, size: Math.max(3, pt - 3),
      color: t > 0.55 ? (kind === "broader" ? "var(--broad-dot)" : "var(--aside-dot-on)") : "var(--faint)",
      opacity: (0.35 + 0.55 * seg(0, 0.06)) * (1 - 0.35 * finale),
    };
  });

  // The brief card grows out of the Exact lane into the open field.
  const card = { x: P, y: cloudTop, w: W - 2 * P, h: wellTop - G - cloudTop };
  const from = { x: lx.exact, y: wellTop, w: lw("exact"), h: IP * 2 + headH };
  const pairW = exactLabels.length ? exactLabels.reduce((s, l) => s + chipW(l), 0) + chipGap * (exactLabels.length - 1) : 0;
  const side = !narrow || card.h < 118;
  const cpad = card.h < 80 ? 12 : narrow ? 16 : 22;
  const docks: [number, number][] = exactLabels.map((_label, i) => {
    const before = exactLabels.slice(0, i).reduce((s, x) => s + chipW(x) + chipGap, 0);
    return side
      ? [card.x + card.w - cpad - pairW + before, card.y + card.h / 2 - chipH / 2]
      : [card.x + cpad + before, card.y + card.h - cpad - chipH];
  });
  const cardView: CardView = {
    x: mix(from.x, card.x, finale), y: mix(from.y, card.y, finale), w: mix(from.w, card.w, finale), h: mix(from.h, card.h, finale),
    opacity: Math.min(1, finale * 4), content, pad: cpad, padRight: side ? pairW + cpad * 2 : cpad,
    padBottom: side ? cpad : chipH + cpad + 10, fontSize: card.h < 96 ? 17 : narrow ? 20 : 24,
    kicker: card.h >= 84, body: card.h >= (side ? 132 : 160) && !compact, radius: mix(14, 18, finale),
  };

  // The few records the story is about.
  const lpFull = fieldH >= 196, lpPad = lpFull ? (narrow ? 12 : 16) : 10;
  const chips: ChipView[] = [];
  exactLabels.forEach((label, i) => {
    const a = i === 0 ? 0.2 : 0.24, t = seg(a, a + 0.1);
    const s: [number, number] = [P + [0.3, 0.55][i] * (W - 2 * P - chipW(label)), cloudTop + [0.5, 0.2][i] * Math.max(0, fieldH - chipH)];
    const e = slot("exact", i, exactLabels[0]);
    let x = mix(s[0], e[0], t), y = mix(s[1], e[1], t) - Math.sin(t * Math.PI) * 30;
    if (dock > 0) { x = mix(x, docks[i][0], dock); y = mix(y, docks[i][1], dock) - Math.sin(dock * Math.PI) * 22; }
    chips.push({ key: `x${i}`, label, x, y, scale: 1, z: finale > 0 ? 4 : 3, tone: t > 0.55 ? "exact" : "neutral",
      shadow: dock > 0 ? `0 8px 20px rgba(74,59,140,${(0.25 * Math.sin(dock * Math.PI)).toFixed(2)})` : "none", flare: false });
  });
  conflictLabels.forEach((label, i) => {
    const a = i === 0 ? 0.26 : 0.28, t = seg(a, a + 0.1);
    const s: [number, number] = [P + [0.78, 0.16][i] * (W - 2 * P - chipW(label)), cloudTop + [0.7, 0.85][i] * Math.max(0, fieldH - chipH)];
    const e = slot("broader", i, conflictLabels[0]);
    chips.push({ key: `c${i}`, label, x: mix(s[0], e[0], t), y: mix(s[1], e[1], t) - Math.sin(t * Math.PI) * 30, scale: 1,
      z: finale > 0 ? 1 : 3, tone: conflict > 0.4 ? "conflict" : t > 0.55 ? "broader" : "neutral", shadow: "none", flare: false });
  });
  if (scene.spotlight) {
    const w = chipW(spotLabel);
    const s: [number, number] = [P + 0.64 * (W - 2 * P - w), cloudTop + 0.15 * Math.max(0, fieldH - chipH)];
    const c: [number, number] = [P + lpPad, cloudTop + lpPad - 4];
    const e = slot("na", 0);
    const lit = spot > 0.3 && toNa < 0.7;
    chips.push({ key: "spot", label: spotLabel, x: mix(mix(s[0], c[0], spot), e[0], toNa),
      y: mix(mix(s[1], c[1], spot), e[1], toNa) - Math.sin(toNa * Math.PI) * 40, scale: 1,
      z: lit ? 7 : toNa >= 0.7 ? 1 : 3, tone: lit ? "spot" : toNa >= 0.7 ? "na" : "neutral",
      shadow: lit ? "0 10px 26px rgba(168,67,106,0.28)" : "none", flare: lit && spot < 1 });
  }

  const ghosts = exactLabels.map((l, i) => { const [x, y] = slot("exact", i, exactLabels[0]); return { x, y, w: chipW(l), opacity: 0.8 * dock }; });
  const b1 = slot("broader", 0), b2 = slot("broader", 1, conflictLabels[0]);
  const bracket = { x: b1[0], y: chipY + chipH + 2, w: conflictLabels.length > 1 ? b2[0] + chipW(conflictLabels[1]) - b1[0] : 0, opacity: conflict };

  const exactLanded = [0.2, 0.24].slice(0, exactLabels.length).filter((a) => p >= a + 0.1).length;
  const broaderLanded = landed.broader + [0.26, 0.28].slice(0, conflictLabels.length).filter((a) => p >= a + 0.1).length;
  const naLanded = landed.na + (scene.spotlight && toNa >= 1 ? 1 : 0);
  const spotEid = scene.spotlight?.eid;
  const lanes: LaneView[] = [
    { key: "exact", label: "Exact", count: exactLanded, opacity: 1, note: narrow ? "in the brief ↑" : "moved into the brief ↑", noteOpacity: dock, noteTone: "exact" },
    { key: "broader", label: "Broader", count: broaderLanded, opacity: 1 - 0.35 * finale,
      note: conflictLabels[0]?.length > 5 ? `${scene.conflict[0]?.eid} vs ${scene.conflict[1]?.eid} · both shown` : "conflict · both shown", noteOpacity: conflict, noteTone: "conflict" },
    { key: "na", label: lw("na") < 150 ? "Set aside" : "Does not apply", count: naLanded, opacity: 1 - 0.35 * finale,
      note: lw("na") < 190 ? "reason kept" : `${spotEid}: ${scene.spotlight_explanation?.verdict.toLowerCase() ?? "set aside"}`, noteOpacity: seg(0.63, 0.66), noteTone: "muted" },
  ].map((l) => ({ ...l, x: lx[l.key as K], y: wellTop, w: lw(l.key as K), h: wellH })) as LaneView[];

  const panel = (key: string, a: number, outAt: number, verdictAt: number, ex: Explanation | null | undefined,
    title: string, cols: string, verdict: string, tone: "na" | "conflict", indent: number): PanelView => {
    const o = Math.min(seg(a, a + 0.03), 1 - seg(outAt, outAt + 0.03));
    const rows = rowsFor(ex, lpFull).map((r, i) => {
      const ro = seg(a + 0.03 + i * 0.022, a + 0.05 + i * 0.022);
      return { ...r, opacity: ro, dx: (1 - ro) * 10 };
    });
    const sentence = ex?.why ?? "";
    return { key, title, cols, x: P, y: cloudTop, w: W - 2 * P, h: fieldH + 8, opacity: o, dy: (1 - seg(a, a + 0.03)) * 10,
      rows, verdict, verdictTone: tone, why: lpFull ? sentence : sentence.split(".")[0] + ".", whyOpacity: seg(verdictAt, verdictAt + 0.025),
      titleIndent: indent, full: lpFull, rowH: lpFull ? Math.max(22, Math.min(30, (fieldH + 8 - 2 * lpPad - 24 - 48) / Math.max(1, rows.length))) : 22 };
  };
  const panels = [
    panel("aside", 0.35, 0.56, 0.47, scene.spotlight_explanation, lpFull ? "Why it does not apply" : "Why set aside",
      "your case · record", "Near match", "na", scene.spotlight ? chipW(spotLabel) + 12 : 0),
    panel("conflict", 0.66, 0.8, 0.77, scene.conflict_explanation, lpFull ? `Why ${scene.conflict[0]?.eid} and ${scene.conflict[1]?.eid} conflict` : "Why they conflict",
      `EID ${scene.conflict[0]?.eid} · EID ${scene.conflict[1]?.eid}`, "Conflict", "conflict", 0),
  ];

  const typed = scene.typed, done = scene.canonical;
  let caseText = typed;
  const dec = clamp((p - 0.06) / 0.07);
  if (dec >= 1) caseText = done;
  else if (dec > 0) {
    const glyphs = "ACDEFGHIKLMNPQRSTVWY", n = Math.floor(done.length * dec);
    const rest = Math.max(0, Math.round(typed.length - (typed.length - done.length) * dec) - n);
    caseText = done.slice(0, n) + Array.from({ length: rest }, (_, j) => glyphs[(j * 7 + Math.floor(p * 900)) % glyphs.length]).join("");
  }
  const atIdx = scene.window.findIndex((r) => r.at);
  const cursor = Math.round(clamp((p - 0.015) / 0.075) * Math.max(0, atIdx));
  const keep = W < 560 ? scene.window.filter((_, i) => Math.abs(i - atIdx) <= 5) : scene.window;
  const ruler = keep.map((r) => {
    const i = scene.window.indexOf(r), resolved = p >= 0.13;
    const state: "idle" | "read" | "cursor" | "hit" = r.at && resolved ? "hit" : i === cursor && !resolved ? "cursor" : i < cursor ? "read" : "idle";
    return { n: r.n, aa: r.at && !resolved ? (scene.typed.match(/p\.([A-Z][a-z]{2})/)?.[1]?.[0] ?? r.aa) : r.aa, state };
  });

  const level = scene.spotlight?.label.split(" · ").pop() ?? "";
  const captions = CAPTIONS.map(([a, b, kicker, raw], k) => {
    const text = captionText(raw, level);
    const fin = k === 0 ? 1 : clamp((p - a) / 0.02), fout = k === CAPTIONS.length - 1 ? 1 : clamp((b - p) / 0.02);
    return { kicker, text, opacity: Math.min(fin, fout), dy: (1 - fin) * 12 - (1 - fout) * 12 };
  });
  const rail = CAPTIONS.map(([a, b]) => clamp((p - a) / (b - a)));

  return { P, narrow, compact, chipH, fsChip, padX, dots, chips, lanes, ghosts, bracket, panels, card: cardView,
    caseText, caseOk: p >= 0.13, ruler, showRuler: !compact, captions, rail };
}
