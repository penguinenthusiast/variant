import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { animate, motion, useInView, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform } from "motion/react";
import { api, type Home, type Results } from "../api/client";
import { useLoad } from "../useLoad";
import SortingScene from "../components/SortingScene";
import "./Home.css";

function Hero() {
  const reduce = useReducedMotion();
  const { scrollY } = useScroll();
  const mx = useMotionValue(0), my = useMotionValue(0);
  const sx = useSpring(mx, { stiffness: 80, damping: 20 }), sy = useSpring(my, { stiffness: 80, damping: 20 });
  const still = (v: number) => (reduce ? 0 : v);
  const deepY = useTransform([scrollY, sy] as never, ([s, y]: number[]) => still(Math.min(s, 900) * 0.12 - y * 8));
  const deepX = useTransform(sx, (x) => still(-x * 10));
  const motifY = useTransform([scrollY, sy] as never, ([s, y]: number[]) => still(Math.min(s, 900) * 0.07 - y * 16));
  const motifX = useTransform(sx, (x) => still(-x * 22));
  const cardsY = useTransform([scrollY, sy] as never, ([s, y]: number[]) => still(-Math.min(s, 900) * 0.06 + y * 22));
  const cardsX = useTransform(sx, (x) => still(x * 30));
  const textY = useTransform(scrollY, (s) => still(Math.min(s, 900) * 0.18));
  const textO = useTransform(scrollY, (s) => 1 - Math.min(1, s / 700) * 0.85);
  const cueO = useTransform(scrollY, (s) => 1 - Math.min(1, s / 160));
  const onMove = (e: React.PointerEvent<HTMLElement>) => {
    if (reduce || window.innerWidth < 760) return;
    const b = e.currentTarget.getBoundingClientRect();
    mx.set((e.clientX - b.left) / b.width - 0.5);
    my.set((e.clientY - b.top) / b.height - 0.5);
  };
  const words = ["Does", "this", "evidence", "apply", "to"];
  return (
    <section id="top" className="hero" onPointerMove={onMove}>
      <motion.div aria-hidden="true" className="hero-deep" style={{ x: deepX, y: deepY }}>
        <svg viewBox="0 0 1600 1080" preserveAspectRatio="xMidYMid slice">
          <g className="fiber">{[[80,140],[260,70],[430,200],[620,100],[990,160],[1190,80],[1400,220],[140,560],[340,820],[720,940],[1060,880],[1320,690],[560,420],[860,300],[1500,480],[240,980]].map(([x,y],i)=><circle key={i} cx={x} cy={y} r={i%2?1.5:2}/>)}</g>
          <path d="M-40 760 C 300 660, 520 880, 860 780 S 1300 620, 1640 700" className="thread" />
          <path d="M-40 820 C 280 740, 560 940, 900 850 S 1320 700, 1640 780" className="thread thin" />
        </svg>
      </motion.div>
      <motion.div aria-hidden="true" className="hero-motif" style={{ x: motifX, y: motifY }}>
        <svg viewBox="0 0 820 820">
          <g className="slowspin">
            <ellipse cx="430" cy="400" rx="330" ry="270" className="eosin" opacity="0.16" />
            <ellipse cx="320" cy="500" rx="250" ry="210" className="hema" opacity="0.09" />
            <ellipse cx="540" cy="560" rx="190" ry="150" className="eosin" opacity="0.2" />
            <path d="M110 300 C 240 170, 540 150, 680 310 S 720 750, 450 810 S 80 690, 110 300 Z" className="outline" />
          </g>
          <g className="hema">{[[270,370,17],[350,460,12],[470,380,15],[540,500,10],[400,590,16],[620,600,13],[300,640,11],[490,690,14],[580,420,9],[220,520,8]].map(([x,y,r],i)=><circle key={i} className="nuc" style={{animationDelay:`-${i*0.7}s`}} cx={x} cy={y} r={r} opacity={0.42}/>)}</g>
        </svg>
      </motion.div>
      <motion.div aria-hidden="true" className="hero-cards" style={{ x: cardsX, y: cardsY }}>
        <div className="float-card bob" style={{ left: 0, top: 0, ["--r" as string]: "-2deg" }}><span className="chip exact">Exact · EID 91</span><b>KRAS G12D · dabrafenib resistance</b><span className="mono muted">Lung adenocarcinoma · level C</span></div>
        <div className="float-card bob" style={{ left: 70, top: 200, animationDelay: "-2s", ["--r" as string]: "1.5deg" }}><span className="chip broader">Broader · KRAS G12</span><b>Poor outcome in NSCLC</b><span className="mono muted">EID 378 · level B · may not apply</span></div>
        <div className="float-card aside bob" style={{ left: 16, top: 400, animationDelay: "-4s", ["--r" as string]: "-1deg" }}><span className="chip na">Does not apply · G12C</span><b>Sotorasib · EID 9431 · level A</b><span className="mono muted">Different alteration from G12D</span></div>
      </motion.div>
      <motion.div className="wrap hero-copy" style={{ y: textY, opacity: textO }}>
        <motion.p className="eyebrow" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease: [0.2, 0, 0, 1] }}>
          Evidence briefs for NSCLC research · EGFR · KRAS · BRAF · ALK
        </motion.p>
        <h1 className="serif hero-title">
          {words.map((w, i) => (
            <span key={w}><motion.span initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.06 + i * 0.08, ease: [0.2, 0, 0, 1] }}>{w}</motion.span>{" "}</span>
          ))}
          <motion.span initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.46, ease: [0.2, 0, 0, 1] }}><em>this</em>&nbsp;tumor?</motion.span>
        </h1>
        <motion.p className="hero-lede" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.4 }}>
          Type a case the way the report reads it. Variant sorts every CIViC record into what applies exactly, what's broader, and what doesn't apply, and says why for each one.
        </motion.p>
        <motion.div className="hero-cta" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, delay: 0.5 }}>
          <Link to="/cases/new" className="btn">Enter a case</Link>
          <Link to="/cases" className="btn ghost">Open the library</Link>
        </motion.div>
      </motion.div>
      <motion.div aria-hidden="true" className="cue" style={{ opacity: cueO }}><span>Scroll to watch a case sort itself</span><i className="bob" /></motion.div>
    </section>
  );
}

const CASES = [
  { tag: "Near match", tone: "na", title: "KRAS G12D, asked about G12C drugs", q: { gene: "KRAS", text: "G12D", cancer: "lung adenocarcinoma", q: "Does the KRAS G12C inhibitor evidence extend to G12D?" }, body: "The G12C records are set aside, each with its reason, and the weak G12D evidence is shown as it is.", foot: "17 G12C records · set aside" },
  { tag: "Needs context", tone: "context", title: "BRAF V600E, no tumor type", q: { gene: "BRAF", text: "V600E", cancer: "", q: "What evidence is there for BRAF V600E?" }, body: "The evidence differs between melanoma, colorectal and lung, so it asks instead of guessing.", foot: "status · context required" },
  { tag: "Conflict", tone: "conflict", title: "EGFR exon 20 FQEA on erlotinib", q: { gene: "EGFR", text: "A763_Y764insFQEA", cancer: "lung adenocarcinoma", q: "Is this exon 20 insertion sensitive to erlotinib?" }, body: "The variant's own record says sensitive; its category says resistant. Both are shown together.", foot: "EID 4497 vs 4650" },
  { tag: "No exact evidence", tone: "broader", title: "ALK R1275Q without a fusion", q: { gene: "ALK", text: "R1275Q", cancer: "lung adenocarcinoma", q: "Is there evidence for ALK R1275Q in lung cancer?" }, body: "It says so plainly, and the one broader record stays labelled as broader.", foot: "EID 1237 · broader only" },
];

function CaseTrack() {
  const ref = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const [vw, setVw] = useState(() => window.innerWidth);
  useEffect(() => { const on = () => setVw(window.innerWidth); window.addEventListener("resize", on); return () => window.removeEventListener("resize", on); }, []);
  const cw = Math.min(440, vw * 0.82) + 40;
  const shift = Math.max(0, CASES.length * cw + 200 - vw + 120);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const x = useTransform(scrollYProgress, (q) => (reduce ? 0 : -q * shift));
  const motifY = useTransform(scrollYProgress, (q) => q * -80);
  return (
    <section id="cases" ref={ref} className="track-section">
      <div className="track-sticky">
        <motion.div aria-hidden="true" className="track-motif" style={{ y: motifY }}>
          <svg viewBox="0 0 820 820"><g className="slowspin"><ellipse cx="410" cy="410" rx="330" ry="270" fill="#A8436A" opacity="0.12" /><ellipse cx="330" cy="470" rx="240" ry="200" fill="#B2A5F0" opacity="0.08" /></g></svg>
        </motion.div>
        <div className="wrap">
          <p className="eyebrow on-dark">What it catches</p>
          <h2 className="serif track-title">Four ways a plausible answer goes wrong</h2>
        </div>
        <div className="track-rail">
          <motion.div className="track" style={{ x }}>
            {CASES.map((c, k) => (
              <TrackCard key={c.title} c={c} k={k} cw={cw} progress={scrollYProgress} shift={shift} vw={vw} />
            ))}
          </motion.div>
        </div>
      </div>
    </section>
  );
}

function TrackCard({ c, k, cw, progress, shift, vw }: { c: (typeof CASES)[number]; k: number; cw: number; progress: ReturnType<typeof useScroll>["scrollYProgress"]; shift: number; vw: number }) {
  const d = useTransform(progress, (q) => Math.min(1, Math.abs(k * cw + cw / 2 - q * shift - vw * 0.42) / (vw * 0.6)));
  const rotate = useTransform(d, (v) => (k % 2 ? 1 : -1) * 1.5 * v);
  const scale = useTransform(d, (v) => 1 - 0.06 * v);
  return (
    <motion.article className="track-card" style={{ marginTop: [10, 46, 0, 34][k], rotate, scale }}>
      <span className={`chip ${c.tone}`}>{c.tag}</span>
      <h3 className="serif"><Link className="track-link" to={`/cases/new?${new URLSearchParams(c.q)}`}>{c.title}</Link></h3>
      <p>{c.body}</p>
      <span className="track-foot"><span className="mono foot">{c.foot}</span><span className="track-try" aria-hidden="true">Try this case →</span></span>
    </motion.article>
  );
}

function Count({ to, active }: { to: number; active: boolean }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!active) return;
    const c = animate(0, to, { duration: 1.2, ease: [0.2, 0, 0, 1], onUpdate: (x) => setV(Math.round(x)) });
    return () => c.stop();
  }, [active, to]);
  return <>{v}</>;
}

function ResultsBand({ r }: { r: Results }) {
  const ref = useRef<HTMLElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.4 });
  const pct = (h: number, t: number) => Math.round((100 * h) / t);
  return (
    <section id="results" ref={ref} className="results">
      <div className="wrap results-row">
        <div className="results-lead">
          <p className="eyebrow">Results · {r.agent_status[1] / 3} unseen cases, scored once</p>
          <div className="serif big"><Count to={pct(r.agent_status[0], r.agent_status[1])} active={seen} />%</div>
          <p>of agent runs reached the right outcome on cases it had never seen. Rules alone reached <Count to={pct(r.template_status[0], r.template_status[1])} active={seen} />%.</p>
        </div>
        <div className="ledger">
          <div><b className="serif">{r.traps[0]}</b><span>records shown as evidence that didn't apply, in <Count to={r.traps[1]} active={seen} /> checks</span></div>
          <div><b className="serif signal">{r.unsafe_repairs[0]}/{r.unsafe_repairs[1]}</b><span>unsafe repairs of an uncertain finding: the first fix for the next version</span></div>
          <div><b className="serif">{Math.round(r.median_seconds)}s</b><span>for an agent run, at about ${r.cost_per_run.toFixed(4)}</span></div>
        </div>
      </div>
      <footer className="wrap results-foot">
        <span className="muted">A research tool. It summarizes published CIViC evidence for human review and does not recommend treatment. <Link to="/how-it-works">How it works</Link> · <Link to="/architecture">Architecture, for contributors</Link></span>
        <Link to="/cases/new" className="btn">Try it with your own case</Link>
      </footer>
    </section>
  );
}

export default function HomePage() {
  const { data, error } = useLoad<Home>(() => api.home(), []);
  return (
    <main id="main" className="home">
      <Hero />
      {error && <p className="wrap muted" role="alert" style={{ padding: 32 }}>Could not load the scene: {error}</p>}
      {data?.scene && <SortingScene scene={data.scene} />}
      <CaseTrack />
      {data?.results && <ResultsBand r={data.results} />}
    </main>
  );
}
