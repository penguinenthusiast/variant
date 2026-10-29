// The Architecture scene (Plan 08, item 4): the snapshot as a genome strand, the packages hung below
// it, a case molecule that changes type as it moves, and a close-up of each package's mechanism.
// Ported from the approved canvas design; every count and name comes from /api/explainer.
import type { CSSProperties } from "react";
import type { Explainer } from "../api/client";

export function archRef(aw: number, ah: number) {
  const ref = aw / Math.max(1, ah) < 0.95 ? { w: 420, h: 960 } : { w: 1240, h: 720 };
  return { ref, scale: Math.min(1.2, aw / ref.w, ah / ref.h) };
}

export const ARCH_STAGES: [number, number][] = [[0, 0.13], [0.13, 0.25], [0.25, 0.38], [0.38, 0.51], [0.51, 0.63], [0.63, 0.76], [0.76, 0.88], [0.88, 1]];
export const ARCH_PATHS = ["snapshot/", "cases.py · loader.py", "normalize/", "match/", "brief/", "agent/", "evaluate/", "workbench/"];

const fmt = (n: number) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");

export function archCaps(x: Explainer): [string, string, string[]][] {
  const s = x.snapshot;
  return [
    ["01 · snapshot/ — the genome", "One frozen CIViC release, copied the way a cell copies its genome: checked once, then never edited.",
      [`variant snapshot pull ${s.release_date} → raw/, sha256 in manifest.json`, "build: join → parse profiles → scope → disease context", "all or nothing: one unreadable record stops the build", `${fmt(s.in_scope)} of ${fmt(s.total)} records kept; two builds give identical files`]],
    ["02 · cases.py, loader.py — the signal", "A case arrives as YAML and crosses five validation layers before anything is matched.",
      ["CaseFile is a strict pydantic model: unknown fields are errors", "every problem is collected, so one run lists them all", "the agent may import cases.py, never labels.py", "type out: CaseFile"]],
    ["03 · normalize/ — transcription", "Text becomes a comparable allele. A finding the report doubts, or text that can't be read, becomes a Stop, like a stop codon: it never raises, it says why.",
      ["uncertainty first: '?', equivocal, possible … stop before any clean-up", "hgvs.parse: one- or three-letter HGVS → canonical form", "proteins: the stated residue is checked against the reference", "type out: NormalizedCase, or Stop(status, message)"]],
    ["04 · match/ — binding", "Every record is a profile: a logic tree of alterations. Leaves are compared with the case, operators combine them, and one grid gives the outcome.",
      ["relations: exact · contains · sibling · negative · absent", "OR takes the best child; AND needs all; NOT needs a tested negative", "alteration is judged before disease, so a near match keeps its reason", "type out: MatchResult, with conflicts and flags"]],
    ["05 · brief/ — expression, with proofreading", "The template states counts, levels and EIDs, nothing more. A guard proofreads every clause the way a polymerase checks each base.",
      ["build_brief never re-matches: outcomes come from the matcher", "the Brief JSON is the source of truth; HTML is rendered from it", "claims.py skips negated clauses and reported requests", "type out: Brief"]],
    ["06 · agent/ — a bounded loop", "The agent reads messy text with the same tools, stepping like a ribosome with a hard limit. The assembler only accepts evidence it was handed.",
      ["an unconfirmed finding stops the run before the model is asked", "at most 12 calls; 3 normalize tries per alteration", "citing an EID outside seen_eids is refused; 'variant-specific' only for exact records", "OpenRouter via the OpenAI client · sha256 cache · $10 cap"]],
    ["07 · evaluate/ — the assay", `Both systems are scored by the same ${x.metrics_good.length + x.metrics_zero.length} metrics against answer keys they never see, like a blinded assay.`,
      [`${x.metrics_good.length} metrics where a hit is good; ${x.metrics_zero.length} that must stay at zero`, "totals are summed across runs, never averaged", "every miss names an EID, so failures can be traced", "held-out sets: scored once, on the frozen tag"]],
    ["08 · workbench/ — the checkpoint", "A person is the last gate. Explanations are derived from the stored brief, and every decision lands in a log that can't be edited.",
      ["FastAPI under /api; React types generated from openapi.json", "SQLite: cases, runs, audit, jobs; triggers block UPDATE and DELETE on audit", "optional access token; per-client limits on agent runs", "review state is read from the latest audit event"]],
  ];
}

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const out = (t: number) => 1 - Math.pow(1 - t, 3);
const snap = (t: number) => { const c1 = 1.4, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const sg = (v: number, a: number, b: number) => clamp((v - a) / (b - a));
const T = (x: number, y: number, s?: number, r?: number) =>
  `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)${r ? ` rotate(${r.toFixed(2)}deg)` : ""}${s != null && s !== 1 ? ` scale(${s.toFixed(3)})` : ""}`;

const PRI = "var(--primary)", SIG = "var(--signal)", INK = "var(--ink)";
const TONE: Record<string, [string, string, string]> = {
  card: ["var(--surface)", INK, "1px solid var(--line)"],
  pri: [PRI, "var(--primary-ink)", `1px solid ${PRI}`],
  soft: ["var(--broad-bg)", "var(--broad-fg)", "1px solid var(--broad-line)"],
  ok: ["var(--ok-bg)", "var(--ok-fg)", "1px solid color-mix(in srgb, var(--ok-fg) 30%, transparent)"],
  bad: ["var(--conflict-bg)", "var(--conflict-fg)", "1px solid color-mix(in srgb, var(--conflict-fg) 30%, transparent)"],
  aside: ["var(--aside-bg)", "var(--aside-fg)", "1px dashed var(--aside-dot)"],
  gate: ["color-mix(in srgb, var(--primary) 5%, transparent)", PRI, "1.5px dashed var(--broad-line)"],
  text: ["transparent", "var(--muted)", "0 solid transparent"],
  ink: ["transparent", INK, "0 solid transparent"],
  warn: ["var(--context-bg)", "var(--context-fg)", "1px solid color-mix(in srgb, var(--context-fg) 25%, transparent)"],
  rule: ["var(--broad-line)", "transparent", "0 solid transparent"],
  rulebad: [SIG, "transparent", "0 solid transparent"],
  ruleok: ["var(--ok-fg)", "transparent", "0 solid transparent"],
};
type Opt = { w?: number; h?: number; fs?: number; b?: boolean; sans?: boolean; rad?: number; pad?: string; wrap?: boolean; center?: boolean; s?: number; r?: number; origin?: string };
export type Item = { label: string; style: CSSProperties };
const I = (label: string, tone: keyof typeof TONE, x: number, y: number, o: number, opt: Opt = {}): Item => {
  const [bg, fg, bd] = TONE[tone], bare = tone === "text" || tone === "ink" || tone.startsWith("rule");
  return { label, style: {
    background: bg, color: fg, border: bd, transform: T(x, y, opt.s, opt.r), opacity: clamp(o),
    width: opt.w ?? "auto", height: opt.h ?? "auto", fontSize: opt.fs ?? 12,
    fontFamily: opt.sans ? "var(--sans)" : "var(--mono)", fontWeight: opt.b ? 600 : 500,
    borderRadius: opt.rad ?? 7, padding: opt.pad ?? (bare ? 0 : "4px 9px"), whiteSpace: opt.wrap ? "normal" : "nowrap",
    textAlign: opt.center ? "center" : "left", transformOrigin: opt.origin ?? "50% 50%",
  } };
};
const line = (x1: number, y1: number, x2: number, y2: number, o: number, tone: keyof typeof TONE = "rule") =>
  I("", tone, x1, y1 - 1, o, { w: Math.hypot(x2 - x1, y2 - y1), h: 2, r: Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI, origin: "0 50%", rad: 1, pad: "0" });

export function archFrame(p: number, W: number, H: number, tm: number, x: Explainer) {
  const portrait = W < H;
  const ST = ARCH_STAGES;
  let cur = ST.findIndex(([, b]) => p < b); if (cur < 0) cur = 7;
  const q = (k: number) => clamp((p - ST[k][0]) / (ST[k][1] - ST[k][0]));
  const capO = (k: number) => Math.min(k === 0 ? 1 : clamp((p - ST[k][0]) / 0.014), k === 7 ? 1 : clamp((ST[k][1] - p) / 0.014));

  const L = portrait ? {
    strand: { x0: 18, x1: 402, y: 46, A: 9, gap: 14 }, title: { x: 16, y: 12, label: `snapshot/ · CIViC ${x.snapshot.release}` }, bands: [] as [string, number, number, number][],
    dropped: { x: 16, y: 72, w: 176 }, labels: { x: 282, y: 330, w: 122 },
    nodes: { case: [16, 118, 250, 54], norm: [16, 188, 250, 54], match: [16, 258, 250, 54], brief: [16, 328, 250, 54], agent: [282, 188, 122, 124], eval: [214, 408, 190, 54], wb: [16, 408, 190, 54] } as Record<string, number[]>,
    loupe: { x: 16, y: 480, w: 388, h: 466 }, text: { x: 32, y: 496, w: 356, fs: 16 }, mech: { x: 32, y: 748, w: 356, h: 190 },
  } : {
    strand: { x0: 40, x1: 1200, y: 64, A: 11, gap: 20 }, title: { x: 40, y: 16, label: `snapshot/ · CIViC release ${x.snapshot.release} · read-only once built` },
    bands: [["reference/", 250, 440, 2], [`evidence.jsonl · ${fmt(x.snapshot.in_scope)}`, 490, 700, 3]] as [string, number, number, number][],
    dropped: { x: 40, y: 112, w: 184 }, labels: { x: 990, y: 120, w: 210 },
    nodes: { case: [40, 190, 170, 66], norm: [250, 190, 190, 66], match: [490, 190, 210, 66], brief: [750, 190, 190, 66], agent: [250, 320, 450, 66], eval: [990, 190, 210, 66], wb: [990, 320, 210, 66] } as Record<string, number[]>,
    loupe: { x: 40, y: 420, w: 1160, h: 280 }, text: { x: 66, y: 440, w: 590, fs: 20 }, mech: { x: 700, y: 440, w: 480, h: 248 },
  };
  L.nodes.labels = [L.labels.x, L.labels.y, L.labels.w, 28];
  const box = (k: string) => ({ x: L.nodes[k][0], y: L.nodes[k][1], w: L.nodes[k][2], h: L.nodes[k][3] });
  const Rt = (k: string): [number, number] => { const b = box(k); return [b.x + b.w, b.y + b.h / 2]; };
  const Lf = (k: string): [number, number] => { const b = box(k); return [b.x, b.y + b.h / 2]; };
  const Tp = (k: string, f = 0.5): [number, number] => { const b = box(k); return [b.x + b.w * f, b.y]; };
  const Bt = (k: string, f = 0.5): [number, number] => { const b = box(k); return [b.x + b.w * f, b.y + b.h]; };
  const anchor = (k: string) => { const b = box(k); return { x: b.x + b.w - 18, y: b.y }; };

  // The genome: the snapshot as a strand that builds during stage 1, then twists.
  const S = L.strand, NB = Math.floor((S.x1 - S.x0) / S.gap) + 1, q0 = q(0);
  const beads: { t: string; c: string; o: number }[] = [], rungs: { t: string; h: number; o: number }[] = [];
  for (let i = 0; i < NB; i += 1) {
    const vis = p >= ST[1][0] ? 1 : clamp((q0 * 1.25 * NB - i) / 3);
    const ph = tm * 0.8 + i * 0.38, z = Math.cos(ph);
    const bx = S.x0 + i * S.gap, ya = S.y + S.A * Math.sin(ph), yb = S.y - S.A * Math.sin(ph);
    const reading = L.bands.some(([, a, b, k]) => bx >= a && bx <= b && (cur === k || cur === 5));
    beads.push({ t: T(bx - 3, ya - 3), c: reading ? PRI : INK, o: vis * (0.5 + 0.4 * Math.max(0, z)) });
    beads.push({ t: T(bx - 3, yb - 3), c: reading ? SIG : "var(--faint)", o: vis * (0.5 + 0.4 * Math.max(0, -z)) });
    rungs.push({ t: T(bx - 1, Math.min(ya, yb)), h: Math.max(1, Math.abs(ya - yb)), o: vis * 0.55 });
  }
  const bands = L.bands.map(([, a, b, k]) => ({ t: T(a, S.y - 17), w: b - a, o: (p >= ST[k][0] ? 0.45 : 0.18) + (cur === k || cur === 5 ? 0.35 : 0) }));
  const map: Item[] = [I(L.title.label, "text", L.title.x, L.title.y, 1, { fs: 11 })];
  L.bands.forEach(([label, a]) => map.push(I(label, "text", a, S.y + 22, 0.9, { fs: 10.5 })));
  map.push(I(`dropped.jsonl · ${fmt(x.snapshot.dropped)} records`, "aside", L.dropped.x, L.dropped.y, 0.35 + 0.65 * sg(p, 0.06, 0.1), { w: L.dropped.w, fs: 11 }));
  map.push(I(portrait ? "labels/ · keys" : "labels/ · answer keys, blinded", "bad", L.labels.x, L.labels.y, 0.3 + 0.7 * sg(p, ST[6][0], ST[6][0] + 0.03), { w: L.labels.w, fs: 11 }));

  const MODS: [string, string, string, number][] = [
    ["case", "Case file", "cases.py · loader.py", 1], ["norm", "Normalize", "normalize/", 2], ["match", "Match", "match/", 3], ["brief", "Brief + guard", "brief/", 4],
    ["agent", "Agent loop", portrait ? "agent/ · ≤ 12 calls" : "agent/ · 5 tools · at most 12 calls", 5],
    ["eval", "Evaluate", portrait ? "evaluate/" : `evaluate/ · ${x.metrics_good.length + x.metrics_zero.length} metrics`, 6], ["wb", "Workbench", portrait ? "workbench/" : "workbench/ · FastAPI · SQLite", 7],
  ];
  const nodes = MODS.map(([k, name, path, st]) => {
    const b = box(k), on = cur === st, built = p >= ST[st][0], tooled = cur === 5 && (k === "norm" || k === "match");
    return { key: k, name, path, on, w: b.w, h: b.h, t: T(b.x, b.y, on ? 1 + 0.03 * Math.sin(q(st) * Math.PI) : 1),
      bg: on ? PRI : tooled ? "color-mix(in srgb, var(--primary) 8%, var(--surface))" : built ? "var(--surface)" : "var(--sunk)",
      fg: on ? "var(--primary-ink)" : INK, sub: on ? "color-mix(in srgb, var(--primary-ink) 80%, transparent)" : "var(--muted)",
      bd: `1.5px ${built || on ? "solid" : "dashed"} ${on ? PRI : "var(--broad-line)"}`,
      sh: on ? `0 0 0 ${(4 + 3 * Math.sin(tm * 2.4)).toFixed(1)}px color-mix(in srgb, var(--primary) 14%, transparent)` : "none", o: built || tooled ? 1 : 0.55 };
  });

  const xAt = (k: string, px: number) => (px - box(k).x) / box(k).w;
  type E = [string, [number, number], [number, number], number];
  const EDGES: E[] = portrait ? [
    ["flow", Bt("case"), Tp("norm"), 2], ["flow", Bt("norm"), Tp("match"), 3], ["flow", Bt("match"), Tp("brief"), 4],
    ["flow", Rt("case"), Tp("agent"), 5], ["tool", [282, 215], [267, 215], 5], ["tool", [282, 285], [267, 285], 5], ["flow", Bt("agent"), Rt("brief"), 5],
    ["flow", Bt("brief", 0.86), Tp("eval", 0.3), 6], ["key", Bt("labels"), Tp("eval", 0.7), 6], ["flow", Bt("brief", 0.3), Tp("wb", 0.4), 7],
  ] : [
    ["gene", [345, S.y + 14], Tp("norm"), 2], ["gene", [595, S.y + 14], Tp("match"), 3],
    ["flow", Rt("case"), Lf("norm"), 2], ["flow", Rt("norm"), Lf("match"), 3], ["flow", Rt("match"), Lf("brief"), 4],
    ["flow", Bt("case"), Lf("agent"), 5], ["tool", Tp("agent", xAt("agent", 345)), Bt("norm"), 5], ["tool", Tp("agent", xAt("agent", 595)), Bt("match"), 5],
    ["flow", Rt("agent"), Bt("brief", 0.3), 5], ["flow", Rt("brief"), Lf("eval"), 6], ["key", Bt("labels"), Tp("eval"), 6], ["flow", Bt("brief", 0.8), Lf("wb"), 7],
  ];
  const edges: { len: number; t: string; dashed: boolean; c: string; o: number; ht: string; ho: number }[] = [];
  const pulses: { t: string; c: string; o: number }[] = [];
  EDGES.forEach(([kind, a, b, st], j) => {
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]), ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
    const g = ease(sg(p, ST[st][0] - 0.005, ST[st][0] + 0.035)), deg = ang * 180 / Math.PI, gl = len * g;
    const c = kind === "key" ? SIG : kind === "gene" || kind === "tool" ? "var(--broad-line)" : PRI;
    const live = cur === st ? 1 : 0.55;
    edges.push({ len: gl, t: T(a[0], a[1] - 1, 1, deg), dashed: kind === "gene" || kind === "tool", c, o: 0.25 + 0.75 * g * live,
      ht: T(a[0] + Math.cos(ang) * gl, a[1] + Math.sin(ang) * gl, 1, deg), ho: (kind === "flow" || kind === "key") && g > 0.96 ? live : 0 });
    if (g >= 1) {
      const ph = (tm * (kind === "tool" ? 0.9 : 0.5) + j * 0.17) % 1;
      const back = kind === "tool" && Math.floor(tm * 0.9 + j * 0.17) % 2 === 1, f = back ? 1 - ph : ph;
      pulses.push({ t: T(a[0] + Math.cos(ang) * len * f, a[1] + Math.sin(ang) * len * f), c, o: Math.sin(ph * Math.PI) * (cur === st ? 0.95 : 0.4) * (kind === "tool" && cur !== 5 ? 0.4 : 1) });
    }
  });

  // The case as it changes type, and the agent run alongside it. Type tags only where there's room.
  const A = { case: anchor("case"), norm: anchor("norm"), match: anchor("match"), brief: anchor("brief"), eval: anchor("eval"), wb: anchor("wb") };
  const hop = (k: number, a: { x: number; y: number }, b: { x: number; y: number }) => { const t = ease(sg(q(k), 0.04, 0.42)); return { x: mix(a.x, b.x, t), y: mix(a.y, b.y, t) - Math.sin(t * Math.PI) * 18 }; };
  const TYPE = ["", "CaseFile", "NormalizedCase", "MatchResult", "Brief", "Brief", "Scorecard", "audit row"];
  const mols: { t: string; c: string; ring: number; o: number; lo: number; lt: string; label: string }[] = [];
  const m1 = cur === 1 ? A.case : cur === 2 ? hop(2, A.case, A.norm) : cur === 3 ? hop(3, A.norm, A.match) : cur === 4 ? hop(4, A.match, A.brief)
    : cur === 5 ? A.brief : cur === 6 ? hop(6, A.brief, A.eval) : cur === 7 ? hop(7, A.eval, A.wb) : null;
  if (m1) {
    const o = cur === 1 ? sg(q(1), 0, 0.12) : 1;
    mols.push({ t: T(m1.x, m1.y), c: SIG, ring: 3 + 2 * Math.sin(tm * 3), o, lo: portrait ? 0 : o, lt: T(Math.min(W - 150, m1.x + 12), m1.y - 30), label: TYPE[cur] });
  }
  if (cur === 5) {
    const ag = box("agent"), qa = q(5), start = { x: ag.x + 16, y: ag.y }, endA = { x: ag.x + ag.w - 18, y: ag.y };
    let pt: { x: number; y: number };
    if (qa < 0.22) { const t = ease(sg(qa, 0.02, 0.2)); pt = { x: mix(A.case.x, start.x, t), y: mix(A.case.y, start.y, t) }; }
    else if (qa < 0.8) {
      const r = 6 * sg(qa, 0.22, 0.78), k = Math.min(5, Math.floor(r)), f = ease(clamp((r - k - 0.5) / 0.5));
      pt = portrait ? { x: start.x + 40, y: mix(ag.y, ag.y + ag.h - 10, (k + f) / 6) } : { x: mix(mix(start.x, endA.x, k / 6), mix(start.x, endA.x, (k + 1) / 6), f), y: ag.y };
    } else { const t = ease(sg(qa, 0.8, 0.96)), e = portrait ? { x: start.x + 40, y: ag.y + ag.h - 10 } : endA; pt = { x: mix(e.x, A.brief.x - 30, t), y: mix(e.y, A.brief.y, t) - Math.sin(t * Math.PI) * 24 }; }
    mols.push({ t: T(pt.x, pt.y), c: "var(--broad-line)", ring: 2, o: 1, lo: portrait ? 0 : 1, lt: T(Math.min(W - 120, pt.x + 12), pt.y - 30), label: "AgentAnswer" });
  }

  // Close-ups, one per package, drawn in a 440 × 240 frame.
  const mech: Item[] = [], mdots: { t: string; c: string; o: number }[] = [];
  const snapM = (qq: number, o: number) => {
    const s = x.snapshot;
    mech.push(I("raw/ · 4 TSV", "card", 0, 96, o, { b: true }));
    mech.push(I("sha256 ✓", "ok", 0, 134, o * sg(qq, 0.04, 0.12)));
    ["join", "parse", "scope", "context"].forEach((g, k) => { const gx = 128 + k * 50; mech.push(I("", "gate", gx, 40, o, { w: 34, h: 150, rad: 10 })); mech.push(I(g, "text", gx - 8, 18, o, { w: 50, center: true, fs: 10.5 })); });
    mech.push(I("", "soft", 330, 26, o, { w: 110, h: 84, rad: 12 }));
    mech.push(I("", "aside", 330, 126, o, { w: 110, h: 90, rad: 12 }));
    let keptN = 0, dropN = 0, kk = 0, dk = 0;
    for (let i = 0; i < 60; i += 1) {
      const kept = i % 5 === 2, t = sg(qq, 0.06 + i * 0.009, 0.34 + i * 0.009), y0 = 70 + ((i * 37) % 11) * 9;
      let px: number, py: number;
      if (kept) {
        const j = kk++, gx = 342 + (j % 8) * 11, gy = 76 + Math.floor(j / 8) * 11;
        if (t < 0.6) { const e = t / 0.6; px = mix(110, 306, e); py = mix(y0, 112, ease(e)); } else { const e = ease((t - 0.6) / 0.4); px = mix(306, gx, e); py = mix(112, gy, e); }
        if (t >= 1) keptN += 1;
      } else {
        const j = dk++, gx = 342 + (j % 9) * 10, gy = 168 + Math.floor(j / 9) * 8;
        if (t < 0.55) { px = mix(110, 245, t / 0.55); py = y0; } else { const e = ease((t - 0.55) / 0.45); px = mix(245, gx, e); py = mix(y0, gy, e) + Math.sin(e * Math.PI) * 16; }
        if (t >= 1) dropN += 1;
      }
      const c = t <= 0 ? "var(--faint)" : kept ? (t > 0.6 ? PRI : "var(--faint)") : (t > 0.55 ? "var(--aside-dot)" : "var(--faint)");
      mdots.push({ t: T(px - 3, py - 3), c, o: o * (t > 0 ? 0.95 : 0) });
    }
    const by = s.dropped_by, gene = s.by_gene;
    mech.push(I("evidence.jsonl", "ink", 340, 32, o, { fs: 11, b: true }));
    mech.push(I(`${fmt(s.in_scope * keptN / 12)} in scope`, "text", 340, 50, o, { fs: 10.5 }));
    mech.push(I("dropped.jsonl", "ink", 340, 132, o, { fs: 11, b: true }));
    mech.push(I(`${fmt(s.dropped * dropN / 48)} with reasons`, "text", 340, 150, o, { fs: 10.5 }));
    mech.push(I(`dropped: gene ${fmt(by.gene ?? 0)} · evidence type ${fmt(by.evidence_type ?? 0)} · negated only ${fmt(by.negated_only ?? 0)}`, "text", 0, 206, o * sg(qq, 0.78, 0.9), { fs: 10.5 }));
    mech.push(I(`kept by gene: ${Object.entries(gene).sort((a, b) => b[1] - a[1]).map(([g, n]) => `${g} ${n}`).join(" · ")}`, "text", 0, 224, o * sg(qq, 0.84, 0.96), { fs: 10.5 }));
  };
  const caseM = (qq: number, o: number) => {
    const cx = mix(0, 300, ease(sg(qq, 0.08, 0.72)));
    ["YAML", "structure", "file rules", "cross-file", "snapshot"].forEach((_, k) => {
      const lx = 150 + k * 26, passed = cx + 128 > lx + 4;
      mech.push(I("", passed ? "ruleok" : "rule", lx, 40, o, { w: 2, h: 150, rad: 1 }));
      mech.push(I(String(k + 1), passed ? "ok" : "soft", lx - 9, 14, o, { w: 20, center: true, pad: "2px 0", fs: 10.5, rad: 10 }));
    });
    mech.push(I("", "card", cx, 72, o, { w: 128, h: 92, rad: 10 }));
    ["gene: EGFR", `reported: ${x.canonical.split(" ").pop()}`, "cancer: lung adeno…", "CaseFile ✓"].forEach((l, k) => mech.push(I(l, k === 3 ? (cx > 290 ? "ok" : "text") : "ink", cx + 10, 80 + k * 19, o, { fs: 10.5, pad: k === 3 ? "1px 6px" : "0" })));
    mech.push(I("1 YAML · 2 structure · 3 file rules · 4 cross-file · 5 vs snapshot", "text", 0, 204, o, { fs: 10.5 }));
    mech.push(I("labels.py · evaluator only", "bad", 0, 4, o * sg(qq, 0.5, 0.62), { fs: 10.5 }));
    mech.push(I("collected, not raised", "text", 0, 224, o * sg(qq, 0.74, 0.86), { fs: 10.5 }));
  };
  const normM = (qq: number, o: number) => {
    const pos = x.canonical.split(" ").pop() ?? "", n = Number(pos.slice(1, -1));
    const split = ease(sg(qq, 0.12, 0.28)), merge = ease(sg(qq, 0.34, 0.46));
    mech.push(I(x.reported, "card", 0, 40, o * (1 - split)));
    [x.reported.split(" ")[0], pos].forEach((tk, k) => {
      mech.push(I(tk, "soft", mix(mix(18 + k * 60, 104, split), 196, merge), mix(mix(40, 14 + k * 40, split), 44, merge), o * split * (1 - merge)));
    });
    mech.push(I(pos, "pri", 196, 40, o * sg(qq, 0.44, 0.5), { b: true, s: 0.9 + 0.1 * snap(sg(qq, 0.44, 0.56)) }));
    mech.push(I("clean-up + hgvs.parse", "text", 170, 74, o * sg(qq, 0.46, 0.54), { fs: 10 }));
    x.window.filter((r) => Math.abs(r.n - n) <= 1).forEach((r, k) => {
      const refAA = r.at ? pos[0] : r.aa;
      mech.push(I(`${refAA}${r.n}`, r.at ? "ok" : "card", 286 + k * 52, 14, o * sg(qq, 0.5 + k * 0.03, 0.58 + k * 0.03), { fs: 10.5, pad: "3px 6px" }));
    });
    mech.push(I(`proteins: residue ${n} is ${pos[0]} ✓`, "text", 286, 44, o * sg(qq, 0.6, 0.66), { fs: 10 }));
    mech.push(I("Allele · change", "soft", 286, 72, o * sg(qq, 0.64, 0.72), { b: true }));
    mech.push(I(x.canonical, "text", 286, 102, o * sg(qq, 0.66, 0.74), { fs: 10.5 }));
    mech.push(I("rearranged? (FISH equivocal)", "card", mix(0, 60, ease(sg(qq, 0.6, 0.72))), 160, o * sg(qq, 0.56, 0.62)));
    mech.push(I("■ Stop · cannot_normalize", "bad", 262, 160, o * sg(qq, 0.74, 0.8), { b: true, rad: 4, s: 0.9 + 0.1 * snap(sg(qq, 0.74, 0.84)) }));
    mech.push(I("an unconfirmed finding stops first; nothing raises", "text", 0, 206, o * sg(qq, 0.8, 0.9), { fs: 10.5 }));
  };
  const matchM = (qq: number, o: number) => {
    const prof = x.or_profile, leaves = prof ? prof.name.split(" OR ").slice(0, 3) : [x.canonical];
    mech.push(I(prof ? `EID ${prof.eid} · ${prof.name}` : x.canonical, "text", 0, 0, o, { fs: 10.5 }));
    const rootOn = sg(qq, 0.46, 0.54);
    leaves.forEach((leaf, k) => {
      const lx = 40 + k * 136, exact = leaf === x.canonical, on = sg(qq, 0.14 + k * 0.1, 0.2 + k * 0.1);
      mech.push(line(214, 58, lx + 42, 98, o * sg(qq, 0.06, 0.14)));
      mech.push(I(leaf.split(" ").pop() ?? leaf, on > 0.5 ? (exact ? "pri" : "aside") : "card", lx, 98, o, { w: 84, center: true, b: true, s: 0.92 + 0.08 * snap(on) }));
      mech.push(I(exact ? "exact" : "sibling", exact ? "ink" : "text", lx, 130, o * on, { w: 84, center: true, fs: 10.5 }));
    });
    mech.push(I(rootOn > 0.5 ? "OR → exact" : "OR", rootOn > 0.5 ? "pri" : "soft", 168, 26, o, { w: 92, center: true, b: true, s: 0.94 + 0.06 * snap(rootOn) }));
    const eq = sg(qq, 0.6, 0.7);
    mech.push(I("exact", "pri", 0, 172, o * eq, { fs: 11 }));
    mech.push(I("×", "ink", 58, 175, o * eq, { fs: 12 }));
    mech.push(I(`${x.disease.toLowerCase()} · same`, "soft", 76, 172, o * sg(qq, 0.64, 0.74), { fs: 11 }));
    mech.push(I("=", "ink", 284, 175, o * sg(qq, 0.68, 0.76), { fs: 12 }));
    mech.push(I("EXACT", "pri", 302, 168, o * sg(qq, 0.72, 0.8), { b: true, fs: 13, pad: "6px 14px", s: 0.9 + 0.1 * snap(sg(qq, 0.72, 0.84)) }));
    mech.push(I(`for ${x.canonical.split(" ").pop()}: ${x.counts.exact} exact · ${x.counts.broader} broader · ${x.counts.set_aside} set aside`, "text", 0, 220, o * sg(qq, 0.82, 0.92), { fs: 10.5 }));
  };
  const briefM = (qq: number, o: number) => {
    mech.push(I("", "gate", 190, 20, o, { w: 38, h: 196, rad: 12 }));
    mech.push(I("claims.py", "text", 174, 0, o, { w: 70, center: true, fs: 10.5 }));
    mech.push(I("", "card", 262, 14, o, { w: 178, h: 206, rad: 14 }));
    mech.push(I("Brief JSON", "ink", 276, 22, o, { b: true, fs: 11 }));
    const first = x.therapies[0];
    const SENT: [string, string][] = [[first ? `EID ${first.eids[0]} reports ${first.finding} to ${first.name.toLowerCase()}, level ${first.level}.` : "EID 1234 reports response, level A.", "pass"],
      ["This brief does not recommend a therapy.", "skip"], [`${first?.name ?? "Drug X"} should be given first.`, "block"]];
    SENT.forEach(([txt, fate], k) => {
      const t = sg(qq, 0.08 + k * 0.2, 0.34 + k * 0.2), sy = 30 + k * 62;
      let px: number, py: number, tone: keyof typeof TONE = "card", r = 0, tag = "";
      if (fate === "block") {
        if (t < 0.5) { px = mix(0, 40, out(t * 2)); py = sy; } else { const e = ease((t - 0.5) * 2); px = mix(40, 0, e); py = mix(sy, 186, e); r = -4 * e; }
        tone = t > 0.45 ? "bad" : "card"; tag = t >= 1 ? "✕ advice · blocked (example)" : "";
      } else {
        const e = ease(t); px = mix(0, 272, e); py = mix(sy, 44 + k * 74, e);
        tone = t > 0.55 ? (fate === "pass" ? "ok" : "aside") : "card"; tag = t >= 1 ? (fate === "pass" ? "✓ states evidence" : "○ negated · skipped") : "";
      }
      mech.push(I(txt, tone, px, py, o * sg(qq, 0.02 + k * 0.2, 0.08 + k * 0.2), { w: 158, wrap: true, fs: 10.5, r }));
      if (tag) mech.push(I(tag, "text", fate === "block" ? 0 : 276, fate === "block" ? 226 : 98 + k * 74, o, { fs: 9.5 }));
    });
    mech.push(I("render.py → one HTML page", "text", 276, 204, o * sg(qq, 0.84, 0.94), { fs: 9.5 }));
  };
  const agentM = (qq: number, o: number) => {
    const calls = Math.max(1, x.trace_calls), rows = [...x.trace.map((s) => [`${s.label} · ${s.ok ? "✓" : "✕"}`, s.ok ? "ok" : "bad"]), ["Wrote the brief · ✓", "ok"]].slice(0, calls) as [string, keyof typeof TONE][];
    const steps = Math.min(calls, Math.floor(sg(qq, 0.08, 0.7) * (calls + 1)));
    mech.push(I(`${steps} of 12 tool calls`, "ink", 0, 0, o, { fs: 11, b: true }));
    for (let k = 0; k < 12; k += 1) mech.push(I(k < steps ? String(k + 1) : "", k < steps ? "pri" : "card", k * 36, 22, o, { w: 32, h: 22, center: true, fs: 10, pad: "3px 0", rad: 6 }));
    const rr = calls * sg(qq, 0.08, 0.7), ck = Math.min(calls - 1, Math.floor(rr));
    mech.push(I("", "gate", mix(ck * 36, (ck + 1) * 36, ease(clamp((rr - ck - 0.55) / 0.45))) - 2, 18, o, { w: 36, h: 30, rad: 8 }));
    rows.forEach(([l, tone], k) => { const v = k < steps ? 1 : 0; mech.push(I(l, tone, (1 - v) * -12, 60 + k * 24, o * v, { fs: 10.5, pad: "2px 7px" })); });
    const seen = x.trace.map((s) => s.detail).find((d) => /records read in full/.test(d))?.match(/EID ([\d, ]+)/)?.[1].replace(/,/g, "") ?? "";
    mech.push(I("", "soft", 270, 60, o, { w: 170, h: 100, rad: 12 }));
    mech.push(I("seen_eids", "ink", 282, 66, o, { fs: 11, b: true }));
    mech.push(I(seen, "text", 282, 86, o * (steps >= calls - 1 ? 1 : 0), { w: 150, wrap: true, fs: 10.5 }));
    mech.push(I("assembler", "gate", 270, 172, o, { w: 170, center: true, b: true, fs: 11, pad: "7px 0", rad: 10 }));
    const it = sg(qq, 0.74, 0.84), ib = sg(qq, 0.84, 0.94);
    const ix = it < 1 ? mix(160, 262, out(it)) : mix(262, 168, ease(ib)), iy = it < 1 ? mix(222, 184, out(it)) : mix(184, 214, ease(ib)) - Math.sin(ib * Math.PI) * 14;
    mech.push(I(ib > 0.2 ? "EID 9431 ✕" : "EID 9431", "bad", ix, iy, o * sg(qq, 0.72, 0.76), { fs: 10.5, r: ib * -8 }));
    mech.push(I("example: a citation it never received is refused", "text", 0, 226, o * sg(qq, 0.88, 0.96), { fs: 9.5 }));
  };
  const evalM = (qq: number, o: number) => {
    mech.push(I("code at a frozen git tag", "warn", 0, 0, o * sg(qq, 0.04, 0.12), { fs: 10.5 }));
    mech.push(I("labels/", "bad", 0, 92, o, { b: true }));
    mech.push(I("answer keys never reach the agent path", "text", 0, 122, o, { w: 118, wrap: true, fs: 9.5 }));
    mech.push(I("", "rulebad", 128, 30, o, { w: 3, h: 178, rad: 2 }));
    const MET = [...x.metrics_good, ...x.metrics_zero];
    MET.forEach((m, k) => {
      const y = 28 + k * 20, v = sg(qq, 0.12 + k * 0.05, 0.26 + k * 0.05), good = k < x.metrics_good.length;
      mech.push(I(m, "ink", 146, y, o * (0.4 + 0.6 * v), { fs: 10.5 }));
      if (good) { mech.push(I("", "card", 330, y + 3, o, { w: 100, h: 9, rad: 5, pad: "0" })); mech.push(I("", "pri", 330, y + 3, o * (v > 0 ? 1 : 0), { w: 100 * v, h: 9, rad: 5, pad: "0" })); }
      else mech.push(I("must be 0", "bad", 330, y, o * v, { fs: 9.5, pad: "1px 6px" }));
    });
    let cx = 146;
    ["safety", "parity", "messy", "adversarial"].forEach((c, k) => {
      const lit = sg(qq, 0.7 + k * 0.05, 0.76 + k * 0.05);
      mech.push(I(c, lit > 0.5 ? "ok" : "card", cx, 214, o, { fs: 10.5, s: 0.94 + 0.06 * snap(lit) }));
      cx += c.length * 6.4 + 26;
    });
  };
  const wbM = (qq: number, o: number) => {
    mech.push(I("FastAPI · /api · view models", "card", 0, 0, o, { fs: 10.5, b: true }));
    const rows: Record<string, string[]> = { cases: [`W001 · ${x.canonical.split(" ").pop()}`], runs: ["run 1 · agent", "run 2 · rules"], audit: ["created", "approved", "rejected", "approved"] };
    ["cases", "runs", "audit"].forEach((tb, k) => {
      const tx = k * 106;
      mech.push(I("", "card", tx, 40, o, { w: 100, h: 126, rad: 14 }));
      mech.push(I(tb, "ink", tx + 10, 48, o, { b: true, fs: 11 }));
      const n = tb === "audit" ? 1 + Math.floor(sg(qq, 0.08, 0.62) * 3.99) : rows[tb].length;
      rows[tb].slice(0, n).forEach((r, j) => mech.push(I(r, "soft", tx + 7, 72 + j * 22, o * (tb === "audit" ? sg(qq, 0.08 + j * 0.14, 0.14 + j * 0.14) : 1), { w: 88, fs: 9, pad: "2px 5px", rad: 5 })));
    });
    ([["UPDATE audit", 0.3, 64], ["DELETE audit", 0.56, 112]] as [string, number, number][]).forEach(([l, t0, y]) => {
      const a = sg(qq, t0, t0 + 0.08), b = sg(qq, t0 + 0.08, t0 + 0.18);
      mech.push(I(b > 0.1 ? `${l} ✕` : l, "bad", a < 1 ? mix(366, 318, out(a)) : mix(318, 360, ease(b)), y - Math.sin(b * Math.PI) * 10, o * sg(qq, t0 - 0.04, t0), { fs: 10, r: b * 6 }));
    });
    mech.push(I("triggers refuse both", "text", 212, 172, o * sg(qq, 0.5, 0.6), { fs: 10 }));
    mech.push(I("openapi.json → schema.d.ts → React", "soft", 0, 196, o * sg(qq, 0.7, 0.8), { fs: 10 }));
    mech.push(I("review state = the latest audit event", "text", 0, 226, o * sg(qq, 0.8, 0.9), { fs: 9.5 }));
  };
  const M = [snapM, caseM, normM, matchM, briefM, agentM, evalM, wbM];
  M.forEach((fn, k) => { const o = capO(k); if (o > 0.01) fn(q(k), o); });
  const ms = Math.min(L.mech.w / 440, L.mech.h / 240);
  const mechT = T(L.mech.x + (L.mech.w - 440 * ms) / 2, L.mech.y, ms);
  const caps = archCaps(x).map(([kicker, text, facts], k) => {
    const o = capO(k), fin = k === 0 ? 1 : clamp((p - ST[k][0]) / 0.014);
    return { kicker, text, facts: portrait ? facts.slice(0, 3) : facts, o, dy: (1 - fin) * 10 };
  });
  return { cur, beads, rungs, bands, map, nodes, edges, pulses, mols, mech, mdots, mechT, caps, loupe: L.loupe, text: L.text };
}
