// The How it works scene (Plan 08, item 4): one molecule, scroll-scrubbed through five steps.
// Ported from the approved canvas design. Every number it draws comes from /api/explainer;
// the helix, ribosome and protein are the design around those numbers.
import type { Explainer } from "../api/client";

export type Ref = { w: number; h: number };
export function howRef(aw: number, ah: number): { ref: Ref; scale: number } {
  const ref = aw / Math.max(1, ah) < 0.95 ? { w: 400, h: 760 } : { w: 1000, h: 640 };
  return { ref, scale: Math.min(1.15, aw / ref.w, ah / ref.h) };
}

export const HOW_STAGES: [number, number][] = [[0, 0.21], [0.23, 0.41], [0.43, 0.68], [0.7, 0.85], [0.87, 1]];

const words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
const say = (n: number) => words[n] ?? String(n);

export function howCaptions(x: Explainer): [string, string][] {
  const [named1, named2] = x.named;
  const pos = x.canonical.split(" ").pop() ?? "";
  const c = x.conflict;
  return [
    ["1 · Read", `A polymerase reads DNA one base at a time and stalls where something is off. Variant reads the report the same way: ${x.reported.split(" ")[0]} is one changed base, the middle letter of codon ${pos.slice(1, -1)}.`],
    ["2 · Translate", `A ribosome turns codons into amino acids. AGC becoming ATC swaps serine for isoleucine, so Variant writes ${x.canonical}, after checking that position ${pos.slice(1, -1)} really is ${pos[0]}.`],
    ["3 · Dock", `Each CIViC record is shaped like the alteration it describes. ${x.counts.exact} fit the ${pos} site exactly; ${x.counts.broader} describe the whole domain and stay labelled broader; the other ${x.counts.set_aside}${named1 && named2 ? `, like ${named2.label} and ${named1.label},` : ""} belong to other sites and are set aside with a reason.`],
    ["4 · Signal", `Pathway maps draw an arrow for activation and a flat bar for inhibition. Here an arrow is a response and a bar is resistance.${c ? ` ${c.therapy} gets both, so the brief shows the conflict instead of picking a side.` : ""}`],
    ["5 · Checkpoint", "What survives becomes the brief. Like a cell-cycle checkpoint, it holds until a reviewer signs it off."],
  ];
}

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const out = (t: number) => 1 - Math.pow(1 - t, 3);
const snap = (t: number) => { const c1 = 1.5, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const T = (x: number, y: number, s?: number, r?: number) =>
  `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)${r ? ` rotate(${r.toFixed(1)}deg)` : ""}${s != null && s !== 1 ? ` scale(${s.toFixed(3)})` : ""}`;
// Theme tokens, so the scene follows light and dark mode.
const INK = "var(--ink)", PRI = "var(--primary)", SIG = "var(--signal)", BRD = "var(--broad-line)", ASIDE = "var(--aside-dot)";

export type Bit = { t: string; o: number; c?: string; d?: number; h?: number; label?: string };

export function howFrame(p: number, W: number, H: number, tm: number, x: Explainer) {
  const seg = (a: number, b: number) => clamp((p - a) / (b - a));
  const portrait = W < H;
  const P = portrait ? 14 : 24;

  // ---- 1 · Read: a helix; a transcription bubble travels with the polymerase ----
  const N = 27, MUT = 13;
  const x0 = P + (portrait ? 12 : 44), x1 = W - P - (portrait ? 12 : 44), dx = (x1 - x0) / (N - 1);
  const bx = (i: number) => x0 + i * dx;
  const hy = portrait ? H * 0.2 : H * 0.27, A = portrait ? 28 : 38;
  const polX = mix(x0 - 50, bx(MUT), ease(seg(0.03, 0.13))) + (x1 + 60 - bx(MUT)) * ease(seg(0.17, 0.23));
  // The helix recedes once the mRNA leaves and is gone before the records start to dock.
  const helixFade = (1 - 0.7 * seg(0.28, 0.38)) * (1 - seg(0.44, 0.52));
  const flip = seg(0.12, 0.15);
  const stubs: Bit[] = [], beads: Bit[] = [];
  for (let i = 0; i < N; i += 1) {
    const ph = tm * 0.7 + i * 0.42;
    const u = out(p < 0.25 ? clamp(1 - Math.abs(bx(i) - polX) / (dx * 3.2)) : 0);
    const yA = mix(hy + A * Math.sin(ph), hy - A - 8, u), yB = mix(hy - A * Math.sin(ph), hy + A + 8, u);
    const z = Math.cos(ph), codon = i >= 12 && i <= 14;
    const half = mix(Math.abs(yB - yA) / 2, 12, u), dir = yB > yA ? 1 : -1;
    for (const [y, d] of [[yA, dir], [yB, -dir]] as const) {
      stubs.push({ t: T(bx(i) - 1, d > 0 ? y : y - half), h: Math.max(1, half), c: codon ? PRI : "var(--faint)",
        o: helixFade * (0.32 + 0.4 * (codon ? 1 : 0.5 + 0.5 * Math.abs(z))) });
    }
    const dA = 7 + 3 * Math.max(0, z), dB = 7 + 3 * Math.max(0, -z);
    beads.push({ t: T(bx(i) - dA / 2, yA - dA / 2), d: dA, c: INK, o: helixFade * (0.45 + 0.4 * Math.max(0, z)) });
    beads.push({ t: T(bx(i) - dB / 2, yB - dB / 2), d: dB, c: INK, o: helixFade * (0.45 + 0.4 * Math.max(0, -z)) });
  }
  const showCodon = clamp(1 - Math.abs(bx(MUT) - polX) / (dx * 3.2)) * (p < 0.25 ? 1 : 0);
  const letters = ["A", flip > 0.5 ? "T" : "G", "C"].map((ch, k) => ({
    label: ch, t: T(bx(12 + k), hy - A - 30, k === 1 ? 1 + 0.25 * Math.sin(flip * Math.PI) : 1), o: showCodon, mut: k === 1 && flip > 0.5,
  }));
  const polO = seg(0.02, 0.05) * (1 - seg(0.21, 0.24));
  const pol = { t: T(polX, hy), o: polO, lt: T(polX - 54, hy + A + 24), lo: portrait ? 0 : polO };
  const mutO = seg(0.13, 0.15) * (1 - seg(0.24, 0.27));
  const mut = { t: T(Math.min(W - P - 170, bx(MUT) + 22), hy - A - 64, 0.9 + 0.1 * mutO), o: mutO };

  // ---- 2 · Translate: an mRNA copy peels off; the ribosome ratchets codon by codon ----
  const mrnaY = portrait ? H * 0.42 : H * 0.49, chainY = mrnaY + (portrait ? 64 : 82);
  const cc = (c: number) => bx(3 * c + 1);
  const mFade = 1 - seg(0.39, 0.44);
  const mrna: Bit[] = [];
  for (let i = 0; i < N; i += 1) {
    const born = clamp((polX - bx(i)) / dx), drop = ease(seg(0.22 + i * 0.0015, 0.29 + i * 0.0015));
    const y = mix(hy - A - 18, mrnaY, drop) + Math.sin(tm * 1.4 + i * 0.6) * 2.5 * drop;
    mrna.push({ t: T(bx(i), y), c: i >= 12 && i <= 14 ? SIG : "color-mix(in srgb, var(--signal) 55%, transparent)", o: born * mFade * (p < 0.06 ? 0 : 1) });
  }
  const mlo = seg(0.26, 0.29) * mFade;
  const mletters = ["A", "U", "C"].map((ch, k) => ({ label: ch, t: T(bx(12 + k), mrnaY + 10), c: k === 1 ? SIG : "var(--muted)", o: mlo }));
  const rp = 8.6 * seg(0.27, 0.39), ck = Math.min(8, Math.floor(rp)), cf = rp - ck;
  const rx = mix(cc(ck), cc(Math.min(8, ck + 1)), ease(clamp((cf - 0.45) / 0.55)));
  const breath = 1 + 0.03 * Math.sin(tm * 3);
  const riboO = seg(0.25, 0.28) * (1 - seg(0.39, 0.42));
  const ribo = { big: T(rx, mrnaY, breath), small: T(rx, mrnaY, 2 - breath), o: riboO, lt: T(rx - 70, mrnaY - 70), lo: portrait ? 0 : riboO };

  const window = x.window.slice(0, 9);
  const pc = portrait ? { x: W * 0.5, y: H * 0.47 } : { x: W * 0.35, y: H * 0.6 };
  const R = portrait ? 66 : 88;
  const fold = ease(seg(0.42, 0.5));
  const d0 = portrait ? 30 : 40, d1 = portrait ? 22 : 26;
  let mutPos = { x: pc.x, y: pc.y - R };
  const res = window.map((r, c) => {
    const em = out(clamp((rp - c - 0.35) / 0.65));
    const ang = (-160 + c * 17.5) * Math.PI / 180;
    const rim = { x: pc.x + Math.cos(ang) * R, y: pc.y + Math.sin(ang) * R };
    const row = { x: cc(c), y: mix(mrnaY + 26, chainY, em) };
    const xx = mix(row.x, rim.x, fold), yy = mix(row.y, rim.y, fold) + Math.sin(tm * 1.1 + c) * 2 * fold;
    if (r.at) mutPos = { x: xx, y: yy };
    const d = mix(d0, d1, fold);
    return { label: r.aa, n: r.n, at: r.at, d, t: T(xx - d / 2, yy - d / 2), nt: T(xx, yy + d / 2 + 3),
      o: em * (1 - 0.55 * seg(0.86, 0.92)), no: em * (1 - fold) };
  });
  const atIndex = Math.max(0, window.findIndex((r) => r.at));
  const emAt = clamp((rp - atIndex - 0.35) / 0.65);
  const ref = x.canonical.split(" ").pop()?.[0] ?? "";
  const ghost = { label: ref, t: T(mutPos.x - 20 - 10 * emAt, mutPos.y - 26 - 12 * emAt), o: emAt * (1 - seg(0.4, 0.45)) * 0.9 };
  const tag = { t: T(Math.min(W - P - 230, cc(atIndex) + 24), chainY - 46), o: seg(0.35, 0.38) * (1 - seg(0.45, 0.48)) };

  // ---- 3 · Dock: records fall toward the protein; only exact records fit the site ----
  const protO = out(seg(0.43, 0.5));
  const prot = { d: R * 2, t: T(pc.x - R, pc.y - R, 0.6 + 0.4 * protO), o: protO * (1 - 0.35 * seg(0.86, 0.92)), lt: T(pc.x - 62, pc.y + R + 14), lo: protO * (1 - seg(0.7, 0.74)) };
  const haloD = R * 2 + 44;
  const halo = { d: haloD, t: T(pc.x - haloD / 2, pc.y - haloD / 2, 1, tm * 4), o: seg(0.55, 0.62) * (1 - 0.6 * seg(0.86, 0.92)) };
  const tray = portrait ? { x: P + 8, y: H * 0.71, w: W - 2 * P - 16, h: H * 0.22 } : { x: W * 0.64, y: H * 0.3, w: W * 0.36 - P - 8, h: H * 0.58 };
  const block = portrait ? { x: W - P - 150, y: H - P - 70, w: 140, h: 34 } : { x: W - P - 160, y: H - P - 64, w: 150, h: 36 };
  const collapse = ease(seg(0.68, 0.74));
  const cloudTop = P + 56, cloudH = portrait ? H * 0.2 : H * 0.26;
  const nBroader = x.counts.broader ?? 0, nAside = x.counts.set_aside ?? 0;
  const landed = { exact: 0, broader: 0, aside: 0 };
  const pitch = Math.max(5, Math.floor(Math.sqrt((tray.w * tray.h) / Math.max(1, nAside))));
  const cols = Math.max(4, Math.floor(tray.w / pitch));
  const bp = Math.max(3, Math.floor(Math.sqrt((block.w * block.h) / Math.max(1, nAside))));
  const bcols = Math.max(1, Math.floor(block.w / bp));
  const dots: Bit[] = [];
  const total = nBroader + nAside, every = Math.max(1, Math.floor(total / Math.max(1, nBroader)));
  let ai = 0, bi = 0;
  for (let i = 0; i < total; i += 1) {
    const kind = (i % every === 0 && bi < nBroader) || ai >= nAside ? "broader" : "aside";
    const h1 = ((i * 73) % 97) / 97, h2 = ((i * 41) % 89) / 89, rank = ((i * 37) % total) / Math.max(1, total - 1);
    const sx = P + 8 + h1 * (W - 2 * P - 16), sy = cloudTop + h2 * cloudH;
    const t = seg(0.5 + rank * 0.14, 0.5 + rank * 0.14 + 0.055), cloudO = seg(0.45, 0.5);
    let px: number, py: number, c: string, d: number, o: number;
    if (kind === "broader") {
      const k = bi++;
      const ang = (30 + k * (300 / Math.max(1, nBroader))) * Math.PI / 180 + tm * 0.05;
      const e = snap(t);
      px = mix(sx, pc.x + Math.cos(ang) * (R + 16), e); py = mix(sy, pc.y + Math.sin(ang) * (R + 16), e) - Math.sin(clamp(t) * Math.PI) * 28;
      c = t > 0.6 ? BRD : "var(--faint)"; d = 7; o = 0.85 * cloudO * (1 - 0.5 * seg(0.86, 0.92));
      if (t >= 1) landed.broader += 1;
    } else {
      const k = ai++;
      const tx = mix(tray.x + (k % cols) * pitch, block.x + (k % bcols) * bp, collapse);
      const ty = mix(tray.y + Math.floor(k / cols) * pitch, block.y + Math.floor(k / bcols) * bp, collapse);
      const toP = Math.atan2(pc.y - sy, pc.x - sx), ax = pc.x - Math.cos(toP) * (R + 34), ay = pc.y - Math.sin(toP) * (R + 34);
      if (t < 0.5) { const e = out(t * 2); px = mix(sx, ax, e); py = mix(sy, ay, e); }
      else { const e = ease((t - 0.5) * 2); px = mix(ax, tx, e); py = mix(ay, ty, e) - Math.sin(e * Math.PI) * 30; }
      c = t >= 0.5 ? ASIDE : "var(--faint)"; d = mix(Math.max(3, pitch - 3), Math.max(2, bp - 1), collapse); o = cloudO * (t >= 1 ? 0.9 : 0.8) * (1 - 0.3 * collapse);
      if (t >= 1) landed.aside += 1;
    }
    dots.push({ t: T(px - d / 2, py - d / 2), d, c, o });
  }
  const trayLabel = collapse > 0.5 ? `${nAside} set aside · each with a reason` : "Set aside · other sites";
  // Collapsed, the label ends at the stage's right edge instead of starting at the block.
  const trayTag = { t: collapse > 0.5 ? T(W - P - 256, block.y - 30) : T(tray.x, tray.y - 34), o: seg(0.62, 0.66), label: trayLabel };
  const named = x.named.slice(0, 2).map((g, k) => {
    const t0 = 0.53 + k * 0.04, t = seg(t0, t0 + 0.07);
    const sx = portrait ? W * (0.25 + k * 0.5) : W * (0.55 + k * 0.2), sy = cloudTop + 20 + k * 30;
    const ax = pc.x + (k ? 1 : -1) * (R + 40), ay = pc.y - R * 0.6;
    const fx = portrait ? (k ? W - P - 100 : P + 8) : (k ? tray.x + tray.w - 92 : tray.x + 170), fy = tray.y - 34;
    let px: number, py: number;
    if (t < 0.5) { const e = out(t * 2); px = mix(sx, ax, e); py = mix(sy, ay, e); }
    else { const e = ease((t - 0.5) * 2); px = mix(ax, fx, e); py = mix(ay, fy, e) - Math.sin(e * Math.PI) * 40; }
    return { label: `${g.label} · ${g.count}`, t: T(px, py, 1, t > 0.45 && t < 0.6 ? Math.sin((t - 0.45) * 40) * 6 : 0), o: seg(t0 - 0.02, t0) * (1 - seg(0.67, 0.7)) };
  });
  const keysIn = x.exact.slice(0, 5);
  const kw = portrait ? 50 : 96, kg = portrait ? 6 : 8, krow = keysIn.length * kw + (keysIn.length - 1) * kg;
  const keyPos = keysIn.map((_, k) => ({ x: pc.x - krow / 2 + k * (kw + kg), y: pc.y - R - (portrait ? 58 : 62) }));
  const keys = keysIn.map((r, k) => {
    const t = seg(0.5 + k * 0.025, 0.56 + k * 0.025), e = snap(t);
    const sx = P + 30 + (((k * 211) % 7) / 7) * (W - 2 * P - 120), sy = cloudTop + ((k * 3) % 5) * 12;
    if (t >= 1) landed.exact += 1;
    return { label: portrait ? String(r.eid) : r.label, t: T(mix(sx, keyPos[k].x, e), mix(sy, keyPos[k].y, e) - Math.sin(clamp(t) * Math.PI) * 26),
      o: seg(0.47, 0.5) * (1 - seg(0.87, 0.91)), glow: t >= 1 ? 3 + 2 * Math.sin(tm * 2 + k) : 0 };
  });
  const legend = { o: seg(0.5, 0.54) * (1 - seg(0.86, 0.9)), ...landed };

  // ---- 4 · Signal: arrow = response, flat bar = resistance, dotted = does not support ----
  const therapies = x.therapies.slice(0, 3);
  const nodesBase = therapies.map((_, k) => portrait
    ? { x: k === 0 ? P + 4 : k === 1 ? W / 2 - 58 : W - P - 120, y: H * 0.735, w: 116, h: 54 }
    : { x: W * 0.7, y: H * (0.22 + 0.17 * k), w: 210, h: 58 });
  const card = portrait ? { x: P, y: H * 0.55, w: W - 2 * P, h: H * 0.45 - P - 8 } : { x: W * 0.54, y: P + 58, w: W * 0.46 - P - 4, h: H - 2 * P - 58 - 74 };
  const toCard = ease(seg(0.87, 0.93));
  const nodes = therapies.map((th, k) => {
    const b = nodesBase[k], rh = portrait ? 40 : 52;
    const r = { x: card.x + 20, y: card.y + (portrait ? 84 : 104) + k * (rh + (portrait ? 8 : 10)) };
    const ap = snap(seg(0.71 + k * 0.03, 0.75 + k * 0.03));
    const conflicting = th.finding === "conflicting";
    const sub = `${portrait ? "" : "level "}${th.level} · ${conflicting ? (portrait ? "conflict" : "conflicting") : th.finding}`;
    return { name: th.name, sub, conflicting, w: mix(b.w, card.w - 40, toCard), h: mix(b.h, rh, toCard),
      t: T(mix(b.x, r.x, toCard), mix(b.y, r.y, toCard), 0.85 + 0.15 * ap), o: clamp(ap) };
  });
  type Kind = "arrow" | "bar" | "dot";
  const wanted: { k: number; kind: Kind; eid: number }[] = [];
  therapies.forEach((th, k) => {
    if (th.finding === "conflicting" && x.conflict) {
      if (x.conflict.response[0]) wanted.push({ k, kind: "arrow", eid: x.conflict.response[0] });
      if (x.conflict.resistance[0]) wanted.push({ k, kind: "bar", eid: x.conflict.resistance[0] });
      if (x.conflict.no_support[0]) wanted.push({ k, kind: "dot", eid: x.conflict.no_support[0] });
    } else wanted.push({ k, kind: th.finding === "resistance" ? "bar" : "arrow", eid: th.eids[0] });
  });
  const degs = portrait ? [140, 95, 70, 52, 36, 20] : [-40, -12, 14, 32, 50, 64];
  const edgeFade = 1 - seg(0.86, 0.89);
  const edges = wanted.map((w, j) => {
    const same = wanted.filter((v) => v.k === w.k), idx = same.indexOf(w), off = (idx - (same.length - 1) / 2) * (portrait ? 22 : 16);
    const deg0 = degs[Math.min(j, degs.length - 1)] * Math.PI / 180;
    const a = { x: pc.x + Math.cos(deg0) * R, y: pc.y + Math.sin(deg0) * R };
    const nb = nodesBase[w.k];
    const b = portrait ? { x: nb.x + nb.w / 2 + off, y: nb.y } : { x: nb.x, y: nb.y + nb.h / 2 + off };
    const len = Math.hypot(b.x - a.x, b.y - a.y), ang = Math.atan2(b.y - a.y, b.x - a.x), deg = ang * 180 / Math.PI;
    const g = ease(seg(0.72 + j * 0.022, 0.77 + j * 0.022)), gl = len * g;
    const c = w.kind === "arrow" ? PRI : w.kind === "bar" ? SIG : "var(--faint)";
    const ph = (tm * 0.45 + j * 0.23) % 1, pl = w.kind === "dot" ? 0 : ph * gl;
    const label = w.kind === "arrow" ? `${w.eid} →` : w.kind === "bar" ? `${w.eid} ⊣` : `${w.eid} · no support`;
    return { kind: w.kind, c, label: portrait ? String(w.eid) : label, len: gl, t: T(a.x, a.y - 1, 1, deg), o: clamp(g * 4) * edgeFade,
      ht: T(a.x + Math.cos(ang) * gl, a.y + Math.sin(ang) * gl, 1, deg), ho: (g > 0.97 ? 1 : 0) * edgeFade,
      pt: T(a.x + Math.cos(ang) * pl, a.y + Math.sin(ang) * pl), po: (g >= 1 && w.kind !== "dot" ? 0.9 * Math.sin(ph * Math.PI) : 0) * edgeFade,
      lt: T(a.x + Math.cos(ang) * len * 0.42, a.y + Math.sin(ang) * len * 0.42 - (portrait ? 0 : 16)), lo: (g >= 1 ? 1 : 0) * edgeFade * (portrait && j > 2 ? 0 : 1) };
  });

  // ---- 5 · Checkpoint: the nodes become the brief's rows; it waits for a reviewer ----
  const cardV = { w: card.w, h: card.h, t: T(card.x, card.y + (1 - toCard) * 16), o: toCard, co: seg(0.9, 0.95), sh: 0.14 * toCard, fs: portrait ? 19 : 24 };
  const bar = p >= 0.14 && p < 0.35 ? `${x.reported} · codon ${x.canonical.split(" ").pop()?.slice(1, -1)} AGC → ATC` : x.reported;
  const glowD = portrait ? 360 : 520;
  return {
    P, bar, barRead: `→ read as ${x.canonical} ✓`, barOk: seg(0.35, 0.38),
    glow: { d: glowD, t: T(mix(pc.x, W * 0.5, 1 - protO) - glowD / 2, mix(hy, pc.y, protO) - glowD / 2) },
    stubs, beads, letters, pol, mut, mrna, mletters, ribo, res, ghost, tag, prot, halo, dots, keys, named, legend, edges, nodes,
    card: cardV, trayTag, cardTitle: `Exact evidence exists for ${say(therapies.length)} ${therapies.length === 1 ? "therapy" : "therapies"}.`,
  };
}
