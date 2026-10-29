import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useInView, useReducedMotion, useScroll, useSpring, useMotionValueEvent, useAnimationFrame } from "motion/react";
import { api, type Explainer } from "../api/client";
import { useLoad } from "../useLoad";
import { ARCH_PATHS, ARCH_STAGES, archFrame, archRef } from "../components/archLayout";
import { useScene } from "../components/useScene";
import "./HowItWorks.css";
import "./Architecture.css";

function Map({ x }: { x: Explainer }) {
  const section = useRef<HTMLElement>(null);
  const pick = useCallback(archRef, []);
  const { area, p, tm, stage } = useScene(section, pick);
  const f = archFrame(p, stage.width, stage.height, tm, x);
  const rail = ARCH_STAGES.map(([a, b]) => Math.min(1, Math.max(0, (p - a) / (b - a))));
  return (
    <section id="arch" ref={section} className="xp-section" style={{ height: 7400 }}>
      <div className="xp-sticky">
        <div className="wrap ar-shell">
          <div className="ar-top">
            <span className="eyebrow">Architecture</span>
            <div className="xp-rail" aria-hidden="true" style={{ flex: "1 1 200px" }}>{rail.map((v, i) => <span key={i}><span style={{ width: `${v * 100}%` }} /></span>)}</div>
            <span className="ar-path xp-mono">{String(f.cur + 1).padStart(2, "0")} / 08 · {ARCH_PATHS[f.cur]}</span>
            <a href="#inv" className="muted" style={{ fontSize: 13 }}>Skip</a>
          </div>
          <div className="xp-area" ref={area} role="img" aria-label="An animated architecture map: the CIViC snapshot feeds normalize and match; a case flows from the case file through normalize, match and brief to evaluation and the review workbench, with a bounded agent loop that calls the same tools.">
            <div className="xp-stage" style={stage}>
              {f.bands.map((b, i) => <span key={`bd${i}`} className="xp-abs" style={{ width: b.w, height: 34, borderRadius: 10, background: "var(--broad-bg)", opacity: b.o, transform: b.t }} />)}
              {f.rungs.map((r, i) => <span key={`r${i}`} className="xp-abs" style={{ width: 2, height: r.h, background: "var(--broad-line)", opacity: r.o, transform: r.t }} />)}
              {f.beads.map((b, i) => <span key={`b${i}`} className="xp-abs" style={{ width: 6, height: 6, borderRadius: "50%", background: b.c, opacity: b.o, transform: b.t }} />)}
              {f.edges.map((e, i) => <span key={`e${i}`} className="xp-abs" style={{ width: e.len, height: 0, borderTop: `2px ${e.dashed ? "dashed" : "solid"} ${e.c}`, transformOrigin: "0 50%", opacity: e.o, transform: e.t }} />)}
              {f.edges.map((e, i) => <span key={`h${i}`} className="xp-abs" style={{ width: 11, height: 11, margin: "-5.5px 0 0 -9px", background: e.c, clipPath: "polygon(0 0, 100% 50%, 0 100%)", opacity: e.ho, transform: e.ht }} />)}
              {f.pulses.map((u, i) => <span key={`p${i}`} className="xp-abs" style={{ width: 7, height: 7, margin: "-3.5px 0 0 -3.5px", borderRadius: "50%", background: u.c, opacity: u.o, transform: u.t }} />)}
              {f.map.map((m, i) => <span key={`m${i}`} className="xp-abs ar-item" style={m.style}>{m.label}</span>)}
              {f.nodes.map((n) => (
                <div key={n.key} className="xp-abs ar-node" style={{ width: n.w, height: n.h, background: n.bg, border: n.bd, boxShadow: n.sh, opacity: n.o, transform: n.t }}>
                  <b style={{ color: n.fg }}>{n.name}</b><span className="xp-mono" style={{ color: n.sub }}>{n.path}</span>
                </div>
              ))}
              {f.mols.map((m, i) => <span key={`mo${i}`} className="xp-abs" style={{ width: 16, height: 16, margin: "-8px 0 0 -8px", borderRadius: "50%", background: m.c, boxShadow: `0 0 0 ${m.ring.toFixed(1)}px color-mix(in srgb, var(--signal) 18%, transparent)`, opacity: m.o, transform: m.t }} />)}
              {f.mols.map((m, i) => <span key={`ml${i}`} className="xp-abs xp-mono ar-type" style={{ opacity: m.lo, transform: m.lt }}>{m.label}</span>)}
              <div className="xp-abs" style={{ left: f.loupe.x, top: f.loupe.y, width: f.loupe.w, height: f.loupe.h, borderRadius: 18, background: "var(--surface)", border: "1px solid var(--line)", boxShadow: "var(--shadow)" }} />
              {f.caps.map((c) => (
                <div key={c.kicker} className="xp-abs ar-cap" aria-hidden={c.o < 0.5} style={{ left: f.text.x, top: f.text.y, width: f.text.w, opacity: c.o, transform: `translateY(${c.dy}px)` }}>
                  <span className="xp-mono" style={{ fontSize: 12, letterSpacing: "0.06em", color: "var(--signal)" }}>{c.kicker}</span>
                  <p className="serif" style={{ fontSize: f.text.fs }}>{c.text}</p>
                  <ul>{c.facts.map((t) => <li key={t}><span aria-hidden="true">›</span><span>{t}</span></li>)}</ul>
                </div>
              ))}
              <div aria-hidden="true" className="xp-abs" style={{ width: 440, height: 240, transformOrigin: "0 0", transform: f.mechT }}>
                {f.mdots.map((d, i) => <span key={`d${i}`} className="xp-abs" style={{ width: 6, height: 6, borderRadius: "50%", background: d.c, opacity: d.o, transform: d.t }} />)}
                {f.mech.map((m, i) => <span key={`k${i}`} className="xp-abs ar-item" style={m.style}>{m.label}</span>)}
              </div>
              <p className="sr-only">{f.caps.map((c) => `${c.kicker}. ${c.text} ${c.facts.join(". ")}.`).join(" ")}</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

const RULES: [string, string, string][] = [
  ["cases.py · labels.py", "The agent never sees an answer key.", "The agent path imports cases.py only. labels.py is loaded by the evaluator and the tests."],
  ["normalize/case.py", "A doubted finding is never repaired.", "'?', equivocal, possible and the like stop the finding before any clean-up, in the rules and, before the model is asked, in the agent loop."],
  ["normalize/case.py", "Bad input never crashes normalization.", "normalize_case returns a Stop with a status and a message instead of raising."],
  ["snapshot/build.py", "The snapshot is all-or-nothing and repeatable.", "Any record the build can't interpret raises one BuildError and nothing is written. Two builds give identical files."],
  ["brief/build.py", "Only the matcher decides outcomes.", "build_brief never re-matches; every record keeps the outcome the matcher gave it."],
  ["agent/tools.py · answer.py", "A citation must have been seen.", "Every EID a tool returns goes into seen_eids; the assembler refuses any other, and 'variant-specific' only for exact records."],
  ["brief/claims.py", "Briefs describe; they never recommend.", "The advice guard checks every clause, and forbidden_claims must stay at zero."],
  ["evaluate/freeze.py", "Held-out cases are scored once, on frozen code.", "The freeze check compares scoring code and reference data with the frozen tag."],
  ["workbench/store.py", "Review history can't be rewritten.", "SQLite triggers refuse UPDATE and DELETE on the audit table."],
  ["agent/client.py", "Spending has a hard ceiling.", "A ledger records every call and stops at $10 in total; repeated requests come from a sha256-keyed cache."],
];

function Invariants() {
  const section = useRef<HTMLElement>(null);
  const reduce = useReducedMotion() ?? false;
  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end end"] });
  const smooth = useSpring(scrollYProgress, { stiffness: 140, damping: 30, mass: 0.4 });
  const [pi, setPi] = useState(0);
  useMotionValueEvent(reduce ? scrollYProgress : smooth, "change", setPi);
  const visible = useInView(section);
  const [tm, setTm] = useState(0);
  useAnimationFrame((t) => { if (visible && !reduce) setTm(t / 1000); });
  const [vw, setVw] = useState(() => window.innerWidth);
  useEffect(() => { const on = () => setVw(window.innerWidth); window.addEventListener("resize", on); return () => window.removeEventListener("resize", on); }, []);

  const cw = Math.min(380, vw * 0.8), gap = 40, lead = Math.max(24, (vw - Math.min(vw, 1400)) / 2 + 32);
  const width = lead * 2 + RULES.length * cw + (RULES.length - 1) * gap;
  const x = -pi * Math.max(0, width - vw);
  const top = (bx: number) => 22 + 9 * Math.sin(bx * 0.011 + tm * 0.9);
  const bot = (bx: number) => 318 + 9 * Math.sin(bx * 0.011 + tm * 0.9 + Math.PI);
  const fork = (tm * 140) % width;
  const beads = [];
  for (let bx = 0; bx <= width; bx += 18) {
    if (bx + x < -40 || bx + x > vw + 40) continue;
    const near = Math.max(0, 1 - Math.abs(bx - fork) / 90), d = 5 + 3 * near;
    beads.push(<span key={`t${bx}`} className="ar-bead" style={{ width: d, height: d, background: near > 0.3 ? "#EEE9F4" : "#B2A5F0", opacity: 0.55 + 0.4 * near, transform: `translate3d(${bx - 2.5}px,${(top(bx) - 2.5).toFixed(1)}px,0)` }} />);
    beads.push(<span key={`b${bx}`} className="ar-bead" style={{ width: d, height: d, background: near > 0.3 ? "#EEE9F4" : "#EE9DBD", opacity: 0.5 + 0.4 * near, transform: `translate3d(${bx - 2.5}px,${(bot(bx) - 2.5).toFixed(1)}px,0)` }} />);
  }
  return (
    <section id="inv" ref={section} className="ar-inv" style={{ height: 3000 }}>
      <div className="ar-inv-sticky">
        <div className="wrap" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <p className="eyebrow" style={{ margin: 0, color: "#B3ACC2" }}>Invariants · the base pairs</p>
          <h2 className="serif">Ten rules that hold the strand together. Break one and a test fails.</h2>
        </div>
        <div style={{ position: "relative", height: 340 }}>
          <div style={{ position: "absolute", left: 0, top: 0, height: 340, width, transform: `translate3d(${x.toFixed(1)}px,0,0)` }}>
            {RULES.map(([where, rule, how], k) => {
              const cx = lead + k * (cw + gap), mid = cx + cw / 2;
              const d = Math.min(1, Math.abs(mid + x - vw / 2) / (vw * 0.7)), dy = (k % 2 ? 1 : -1) * 6 * d, focus = d < 0.22;
              const rc = focus ? "#B2A5F0" : "#5A5470";
              return (
                <div key={rule}>
                  <span className="ar-rung" style={{ background: rc, height: Math.max(2, 60 + dy - top(mid)), transform: `translate3d(${mid - 1}px,${top(mid).toFixed(1)}px,0)` }} />
                  <span className="ar-rung" style={{ background: rc, height: Math.max(2, bot(mid) - 280 - dy), transform: `translate3d(${mid - 1}px,${(280 + dy).toFixed(1)}px,0)` }} />
                  <article className="ar-card" style={{ left: cx, width: cw, borderColor: focus ? "#7E6FC9" : "#3A3648", transform: `translateY(${dy.toFixed(1)}px) scale(${(1 - 0.04 * d).toFixed(3)})` }}>
                    <span className="xp-mono" style={{ fontSize: 12, color: "#B2A5F0" }}>{String(k + 1).padStart(2, "0")} · {where}</span>
                    <h3 className="serif">{rule}</h3>
                    <p>{how}</p>
                  </article>
                </div>
              );
            })}
            {beads}
          </div>
        </div>
      </div>
    </section>
  );
}

function RunIt({ x }: { x: Explainer }) {
  const d = x.snapshot.release_date;
  const CMDS: [string, string][] = [
    ["# install, with the review workbench", "uv sync --extra workbench"],
    ["# copy one CIViC release", `uv run variant snapshot pull ${d}`],
    ["# then build the evidence table from it", `uv run variant snapshot build ${d}`],
    ["# read one alteration", `uv run variant normalize EGFR "p.Ser768Ile" --snapshot ${d}`],
    ["# the rules-only brief for a pilot case", `uv run variant brief data/pilot/cases/P02-kras-g12d.yaml --snapshot ${d}`],
    ["# score a system on the development set", `uv run variant evaluate --system template --set dev --snapshot ${d}`],
    ["# one agent run (needs OPENROUTER_API_KEY)", `uv run --env-file .env variant agent run data/pilot/cases/P02-kras-g12d.yaml --model <model-id> --snapshot ${d}`],
    ["# the review workbench on localhost:8000", `uv run --extra workbench variant workbench --snapshot ${d}`],
  ];
  const TREE: [string, string, number][] = [
    ["src/variant/", "", 0], ["snapshot/", "download, build, records, profiles, diseases", 1], ["normalize/", "hgvs, proteins, catalog, case", 1],
    ["match/", "relations, classify, conflicts, matcher", 1], ["brief/", "model, build, claims, render", 1], ["agent/", "client, tools, loop, answer", 1],
    ["evaluate/", "runner, metrics, compare, freeze, failures", 1], ["workbench/", "api, views, explain, explainer, guard, store, app", 1],
    ["cases.py · labels.py · loader.py · cli.py", "", 1], ["web/", "React 19 · Vite · TypeScript · Motion", 0],
    ["data/", "snapshots, reference, pilot, messy, adversarial, uncertain, heldout", 0], ["tests/", "pytest, with a scripted model for agent runs", 0],
  ];
  return (
    <section id="run" className="wrap ar-run">
      <div className="ar-run-col">
        <p className="eyebrow" style={{ margin: 0 }}>Run it locally</p>
        <h2 className="serif">From a fresh clone to the workbench in eight commands.</h2>
        <div className="ar-term">
          {CMDS.map(([note, cmd]) => (
            <div key={cmd}><div style={{ color: "#8F88A0" }}>{note}</div><div className="ar-cmd"><span style={{ color: "#EE9DBD" }}>$ </span>{cmd}</div></div>
          ))}
        </div>
        <p className="muted" style={{ margin: 0 }}>The agent needs an OpenRouter key in <code>.env</code>; everything else runs offline. To share the workbench, set <code>VARIANT_ACCESS_TOKEN</code>.</p>
      </div>
      <div className="ar-run-col" style={{ flexBasis: 380 }}>
        <p className="eyebrow" style={{ margin: 0 }}>Where things live</p>
        <div className="card ar-tree">
          {TREE.map(([name, note, depth]) => <div key={name} style={{ paddingLeft: depth * 22 }}><b style={{ color: depth ? "var(--primary)" : "var(--ink)" }}>{name}</b> <span className="muted">{note}</span></div>)}
        </div>
        <Link to="/how-it-works" className="btn ghost" style={{ alignSelf: "flex-start" }}>Back to the overview</Link>
      </div>
    </section>
  );
}

export default function ArchitecturePage() {
  const { data: x, error } = useLoad<Explainer>(() => api.explainer(), []);
  return (
    <main id="main">
      <section className="wrap xp-hero">
        <div aria-hidden="true" className="spin" /><div aria-hidden="true" className="glow" style={{ background: "radial-gradient(circle, color-mix(in srgb, var(--primary) 16%, transparent), transparent 70%)" }} />
        <p className="eyebrow" style={{ margin: 0 }}>For contributors · architecture</p>
        <h1 className="serif" style={{ maxWidth: "17ch" }}>How Variant works, <em style={{ color: "var(--primary)" }}>module by module</em>.</h1>
        <p className="lede">The same {x?.canonical ?? "EGFR S768I"} case as the overview, followed through the code: which package touches it, what type it becomes and which rules can't be broken. Paths are relative to <code>src/variant/</code>.</p>
        {x && <p className="xp-mono" style={{ margin: 0, fontSize: 14, lineHeight: 1.8, color: "var(--primary)" }}>Python 3.12 · 8 packages · React 19 on FastAPI · CIViC snapshot {x.snapshot.release}, {x.snapshot.in_scope} records in scope</p>}
      </section>
      {error && <p role="alert" className="wrap muted">Could not load the facts: {error}</p>}
      {x && <Map x={x} />}
      <Invariants />
      {x && <RunIt x={x} />}
    </main>
  );
}
