import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { motion } from "motion/react";
import { api, type Preview, type Reading } from "../api/client";
import { JobPanel, useRun } from "../components/AgentJob";
import "./Intake.css";

const EXAMPLES = [
  { id: "near", label: "KRAS G12D", gene: "KRAS", text: "p.Gly12Asp", cancer: "lung adenocarcinoma", question: "Does the KRAS G12C inhibitor evidence extend to G12D?" },
  { id: "typo", label: "A typo", gene: "EGFR", text: "K858R", cancer: "NSCLC", question: "What evidence applies to this EGFR variant?" },
  { id: "dna", label: "DNA notation", gene: "EGFR", text: "c.2303G>T (p.S768I)", cancer: "lung adenocarcinoma", question: "What does the evidence say about EGFR TKIs for this variant?" },
  { id: "notumor", label: "No tumor type", gene: "BRAF", text: "V600E", cancer: "", question: "What evidence applies to this variant?" },
];
const STATUS: Record<Reading["status"], [string, string]> = {
  ok: ["Understood", "ok"], agent: ["Agent needed", "context"], mismatch: ["Check this", "conflict"],
  unread: ["Not read yet", "context"], unsupported: ["Not supported", "na"], scope: ["Outside scope", "na"], empty: ["Waiting", "na"],
};
const CANCER: Record<Reading["cancer"]["kind"], [string, string]> = {
  same: ["NSCLC context", "ok"], broad: ["Wider than NSCLC", "context"], other: ["Outside scope", "na"],
  unrecognised: ["Not recognised", "context"], unknown: ["Not stated", "conflict"],
};

export default function IntakePage() {
  const [params] = useSearchParams();
  // Starts empty (F-6), or with a case passed in the URL from the home page (F-4).
  const [gene, setGene] = useState(params.get("gene") ?? "EGFR");
  const [text, setText] = useState(params.get("text") ?? "");
  const [cancer, setCancer] = useState(params.get("cancer") ?? "");
  const [question, setQuestion] = useState(params.get("q") ?? "");
  const [negative, setNegative] = useState("");
  const [progressed, setProgressed] = useState("");
  const [stage, setStage] = useState("");
  const [specimen, setSpecimen] = useState("");
  const [system, setSystem] = useState<"template" | "agent">("template");
  const [agentReady, setAgentReady] = useState(false);
  const [agentNote, setAgentNote] = useState<string | null>(null);
  const [reading, setReading] = useState<Reading | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [typing, setTyping] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useRun();
  const [agentPreview, setAgentPreview] = useState<Preview | null>(null);
  const timer = useRef<number>(0);

  useEffect(() => {
    api.meta().then((m) => { setAgentReady(m.agent); setAgentNote(m.agent_note ?? null); }).catch(() => setAgentReady(false));
  }, []);
  useEffect(() => {
    const ctl = new AbortController();
    const t = window.setTimeout(() => {
      api.read(gene, text, cancer, ctl.signal).then(setReading).catch(() => {});
      if (text.trim()) api.preview(gene, text, cancer, ctl.signal).then(setPreview).catch(() => setPreview(null));
      else setPreview(null);
    }, 250);
    return () => { window.clearTimeout(t); ctl.abort(); };
  }, [gene, text, cancer]);
  useEffect(() => () => window.clearInterval(timer.current), []);
  // With the agent chosen, preview the protein change the agent would read from messy text (F-16).
  const guess = reading?.status === "agent" && reading.ref && reading.pos && reading.alt ? `${reading.ref}${reading.pos}${reading.alt}` : "";
  useEffect(() => {
    if (system !== "agent" || !guess) { setAgentPreview(null); return; }
    const ctl = new AbortController();
    api.preview(gene, guess, cancer, ctl.signal).then(setAgentPreview).catch(() => setAgentPreview(null));
    return () => ctl.abort();
  }, [system, guess, gene, cancer]);


  const play = (ex: (typeof EXAMPLES)[number]) => {
    window.clearInterval(timer.current);
    setGene(ex.gene); setText(""); setCancer(""); setQuestion(ex.question); setTyping(ex.id);
    if (ex.id === "dna" && agentReady) setSystem("agent");
    const steps: (() => void)[] = [];
    for (let i = 1; i <= ex.text.length; i += 1) steps.push(() => setText(ex.text.slice(0, i)));
    for (let i = 1; i <= ex.cancer.length; i += 1) steps.push(() => setCancer(ex.cancer.slice(0, i)));
    let k = 0;
    timer.current = window.setInterval(() => {
      if (k >= steps.length) { window.clearInterval(timer.current); setTyping(""); return; }
      steps[k](); k += 1;
    }, 40);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const created = await api.createCase({
        question, gene, text, cancer, stage, specimen, system,
        negatives: negative.trim() ? [{ gene: negative.trim().split(" ")[0].toUpperCase(), reported: negative.trim().split(" ").slice(1).join(" ") || negative.trim() }] : [],
        prior: progressed.trim() ? [{ therapy: progressed.trim(), outcome: "progressed" }] : [],
      });
      run.follow(created);
      if (created.job_id) setBusy(false);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const r = reading;
  const [stLabel, stTone] = r ? STATUS[r.status] : STATUS.empty;
  const [ctLabel, ctTone] = r ? CANCER[r.cancer.kind] : CANCER.unknown;
  const has = !!r?.ref;
  const tiles = [
    { k: "Gene", v: gene, on: !!r && r.status !== "empty", warn: r?.status === "scope" },
    { k: "Reference", v: has ? `${r!.ref} · ${r!.ref_name ?? ""}` : "—", on: has, warn: r?.status === "mismatch" },
    { k: "Position", v: has ? String(r!.pos) : "—", on: has, warn: false },
    { k: "Change to", v: has ? `${r!.alt} · ${r!.alt_name ?? ""}` : "—", on: has, warn: false },
  ];
  const level = r?.cancer.level ?? -1;
  const shown = agentPreview ?? preview;
  const total = shown ? shown.exact + shown.broader + shown.set_aside : 0;
  const lanes = [
    { label: "Exact", n: shown?.exact, cls: "exact" },
    { label: "Broader", n: shown?.broader, cls: "broader" },
    { label: "Set aside", n: shown?.set_aside, cls: "aside" },
  ];
  const forecast = agentPreview && agentPreview.status === "brief"
    ? `If the agent reads it as ${guess}: ${agentPreview.exact} exact, ${agentPreview.broader} broader and ${agentPreview.set_aside} set aside.`
    : agentPreview ? `If the agent reads it as ${guess}, the brief will stop: ${agentPreview.message ?? agentPreview.status.replace("_", " ")}`
    : !preview ? "Counts appear as soon as the alteration is read."
    : preview.status === "brief" ? `From the snapshot: ${preview.exact} exact, ${preview.broader} broader and ${preview.set_aside} set aside, each with its reason.`
      : preview.status === "context_required" ? "The brief will stop and ask for the tumor type, and list the records waiting on it."
        : reading?.status === "agent" && system !== "agent" ? "The rules stop at this notation. Choose the agent to read it."
          : `The brief will stop here. ${preview.message ?? preview.status.replace("_", " ")}`;

  return (
    <main id="main" className="wrap intake">
      <div className="intake-head">
        <div>
          <h1 className="serif">Enter a case</h1>
          <p className="muted">Type what the report says. The panel reads it as you type, so you see what Variant understood before anything runs.</p>
        </div>
        <div className="examples">
          <span className="muted">Watch an example:</span>
          {EXAMPLES.map((ex) => (
            <button key={ex.id} type="button" className={`example ${typing === ex.id ? "on" : ""}`} onClick={() => play(ex)}>{ex.label}</button>
          ))}
        </div>
      </div>

      <div className="intake-grid">
        <form className="card form" onSubmit={submit}>
          <fieldset className="pane">
            <legend className="eyebrow">The question</legend>
            <label className="field">What do you want to know?<textarea rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Which EGFR TKIs have evidence for this variant?" required /></label>
          </fieldset>
          <fieldset className="pane">
            <legend className="eyebrow">The alteration</legend>
            <div className="gene-row">
              <label className="field">Gene
                <select value={gene} onChange={(e) => setGene(e.target.value)}>
                  {["EGFR", "KRAS", "BRAF", "ALK", "ROS1", "MET"].map((g) => <option key={g}>{g}</option>)}
                </select>
              </label>
              <label className="field">As reported<input className="mono" value={text} onChange={(e) => setText(e.target.value)} placeholder="L858R, p.Leu858Arg, exon 19 deletion" /></label>
            </div>
          </fieldset>
          <fieldset className="pane">
            <legend className="eyebrow">The tumor</legend>
            <label className="field">Cancer type <small>Blank if the report doesn't say</small><input value={cancer} onChange={(e) => setCancer(e.target.value)} placeholder="lung adenocarcinoma" /></label>
          </fieldset>
          <details className="pane more">
            <summary>More context · negatives, prior therapy, stage</summary>
            <div className="more-grid">
              <label className="field">Tested negative<input value={negative} onChange={(e) => setNegative(e.target.value)} placeholder="ALK fusion" /></label>
              <label className="field">Progressed on<input value={progressed} onChange={(e) => setProgressed(e.target.value)} placeholder="osimertinib" /></label>
              <label className="field">Stage<input value={stage} onChange={(e) => setStage(e.target.value)} placeholder="IV" /></label>
              <label className="field">Specimen<input value={specimen} onChange={(e) => setSpecimen(e.target.value)} placeholder="tumor tissue" /></label>
            </div>
          </details>
        </form>

        <section className="card reader" aria-label="What Variant reads" aria-live="polite">
          <div className="pane">
            <div className="reader-head"><span className="eyebrow">Reading the alteration</span><span className={`pill tone-${stTone}`}>{stLabel}</span></div>
            <div className="tiles">
              {tiles.map((t) => (
                <motion.div key={t.k} className={`tile ${t.warn ? "warn" : t.on ? "on" : ""}`} animate={{ opacity: t.on ? 1 : 0.45, y: t.on ? 0 : 4 }} transition={{ duration: 0.24, ease: [0.2, 0, 0, 1] }}>
                  <b className="mono">{t.v}</b><span className="eyebrow">{t.k}</span>
                </motion.div>
              ))}
            </div>
            <div className="strip" aria-hidden="true">
              {(r?.window.length ? r.window : Array.from({ length: 13 }, (_, i) => ({ n: i, aa: "·", at: false }))).map((s) => (
                <span key={s.n} className={`res2 ${s.at ? (r?.status === "mismatch" ? "bad" : "hit") : ""}`}>{s.aa}<small>{s.n > 0 && (s.n % 5 === 0 || s.at) ? s.n : ""}</small></span>
              ))}
            </div>
            <p className={`reader-msg tone-text-${stTone}`}>{r?.message ?? "Type the alteration as the report gives it."}</p>
          </div>
          <div className="pane">
            <div className="reader-head"><span className="eyebrow">Placing the tumor</span><span className={`pill tone-${ctTone}`}>{ctLabel}</span></div>
            <div className="ladder">
              <span className="ladder-line" /><motion.span className="ladder-fill" animate={{ width: level > 0 ? `${(level / 3) * 75}%` : "0%" }} transition={{ duration: 0.48, ease: [0.2, 0, 0, 1] }} />
              {["Any cancer", "Lung", "NSCLC", "Adenocarcinoma"].map((label, i) => {
                const ask = r?.cancer.kind === "unknown" && i === 3;
                return (
                  <div key={label} className="rung">
                    <span className={`node ${level === i ? "here" : level > i ? "past" : ask ? "ask" : ""}`}>{level === i ? "✓" : ask ? "?" : ""}</span>
                    <span className={level === i ? "rung-here" : "muted"}>{label}</span>
                  </div>
                );
              })}
            </div>
            <p className="reader-msg">{r?.cancer.message ?? ""}</p>
          </div>
          <div className="pane">
            <span className="eyebrow">What the brief will hold</span>
            <div className="bars">
              {lanes.map((l) => (
                <div key={l.label} className="bar-row">
                  <span className={`bar-label ${l.cls}`}>{l.label}</span>
                  <span className="bar"><motion.span className={l.cls} animate={{ width: total && l.n !== undefined ? `${Math.max(2, (100 * l.n) / Math.max(1, shown!.set_aside, shown!.broader, shown!.exact))}%` : "0%" }} transition={{ duration: 0.48, ease: [0.2, 0, 0, 1] }} /></span>
                  <b className={`serif bar-n ${l.cls}`}>{shown?.status === "brief" ? l.n : "–"}</b>
                </div>
              ))}
            </div>
            <p className="reader-msg">{forecast}</p>
            {error && <p role="alert" className="error">{error}</p>}
            {run.error && <p role="alert" className="error">{run.error}</p>}
            <JobPanel job={run.job} />
            <div className="run-row">
              <div role="radiogroup" aria-label="Run with" className="switch">
                <button type="button" role="radio" aria-checked={system === "template"} className={system === "template" ? "on" : ""} onClick={() => setSystem("template")}>Rules · instant</button>
                <button type="button" role="radio" aria-checked={system === "agent"} className={system === "agent" ? "on" : ""} onClick={() => setSystem("agent")} disabled={!agentReady} title={agentReady ? "" : agentNote ?? "The agent isn't available"}>Agent · reads messy text</button>
              </div>
              <button className="btn" onClick={submit} disabled={busy || run.running || !text.trim() || !question.trim()}>{run.running ? "Agent running…" : busy ? "Building…" : "Build the brief"}</button>
            </div>
            {agentNote && <p className="muted small" style={{ margin: 0 }}>{agentNote}</p>}
          </div>
        </section>
      </div>
    </main>
  );
}
