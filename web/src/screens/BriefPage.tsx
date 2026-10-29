import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { AnimatePresence, motion } from "motion/react";
import { api, type BriefView, type EvidenceMap, type Explanation } from "../api/client";
import { useLoad } from "../useLoad";
import "./Brief.css";

const MARK = { "=": "ok", "≈": "near", "≠": "diff", "·": "info" } as const;
const TONE: Record<string, string> = { exact: "exact", broader: "broader", conflict: "conflict", na: "na", context: "context" };

function Inspector({ ex }: { ex: Explanation }) {
  return (
    <motion.div key={ex.key} className={`inspector edge-${ex.tone}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.24, ease: [0.2, 0, 0, 1] }}>
      <div className="insp-head"><span className={`verdict ${TONE[ex.tone]}`}>{ex.verdict}</span><b>{ex.title}</b></div>
      <div className="cmp" role="table" aria-label="Comparison">
        <div className="cmp-row cmp-cols" role="row"><span /><span className="eyebrow">{ex.col_a}</span><span /><span className="eyebrow">{ex.col_b}</span></div>
        {ex.rows.map((r) => (
          <div key={r.label} className="cmp-row" role="row">
            <span className="eyebrow">{r.label}</span><span>{r.a}</span><span className={`mark ${MARK[r.mark]}`} aria-label={r.mark}>{r.mark}</span><span>{r.b}</span>
          </div>
        ))}
      </div>
      <div className="facts">{ex.facts.map((f) => <span key={f}>{f}</span>)}</div>
      <p className="why">{ex.why}</p>
      {ex.eids.length > 1 && <p className="muted small">Records: {ex.eids.slice(0, 24).join(", ")}{ex.eids.length > 24 ? ` and ${ex.eids.length - 24} more` : ""}</p>}
    </motion.div>
  );
}

function MapView({ mp, sel, onSelect }: { mp: EvidenceMap; sel: string; onSelect: (k: string) => void }) {
  const ex = mp.explanations[sel] ?? (mp.default_key ? mp.explanations[mp.default_key] : undefined);
  const isGroupSel = sel.startsWith("group:");
  return (
    <section id="map" className="card pane map" aria-label="Where every record went">
      <div className="map-head">
        <h2 className="serif">Where all {mp.total} records went</h2>
        <span className="muted">Select any record or group to see why it landed there.</span>
      </div>
      <div className="lanes">
        {mp.lanes.map((lane) => (
          <div key={lane.key} className={`blane blane-${lane.key}`}>
            <div className="blane-head"><span className="eyebrow">{lane.label}</span><b className="serif">{lane.count}</b></div>
            <div className="blane-chips">
              {lane.chips.map((c, i) => (
                <motion.button key={c.key} type="button" aria-pressed={sel === c.key} onClick={() => onSelect(c.key)}
                  className={`chip ${c.tone} ${sel === c.key ? "sel" : ""}`} initial={{ opacity: 0, y: 8, scale: 0.94 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ delay: 0.3 + i * 0.04, duration: 0.42, ease: [0.2, 0, 0, 1] }}>{c.label}</motion.button>
              ))}
            </div>
            <div className="bdots" aria-hidden="true">
              {lane.groups.flatMap(([key, n], gi) => Array.from({ length: n }, (_, j) => {
                const on = isGroupSel && sel === key, dim = isGroupSel && sel !== key && lane.key === "set_aside";
                return <span key={`${gi}-${j}`} className={`bdot ${lane.key} ${on ? "on" : ""} ${dim ? "dim" : ""}`} style={{ animationDelay: `${420 + (gi * 40 + j) * 4}ms` }} />;
              }))}
            </div>
          </div>
        ))}
      </div>
      <AnimatePresence mode="wait">{ex && <Inspector ex={ex} />}</AnimatePresence>
    </section>
  );
}

function Review({ view, onDone }: { view: BriefView; onDone: (v: BriefView) => void }) {
  const [who, setWho] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const decide = async (d: "approved" | "rejected") => {
    setError(null);
    try { onDone(await api.review(String(view.run_id), d, who, note)); setNote(""); }
    catch (e) { setError((e as Error).message); }
  };
  const state = view.review_state;
  return (
    <section className="card pane review" aria-label="Review">
      <div className="review-head"><h2>Review</h2><span className={`pill state-${state}`}>{state === "pending" ? "Waiting for review" : state[0].toUpperCase() + state.slice(1)}</span></div>
      <label className="field">Your name<input value={who} onChange={(e) => setWho(e.target.value)} /></label>
      <label className="field">Note <small>Required: what you checked, or what's wrong</small><textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="review-actions">
        <button className="btn" onClick={() => decide("approved")}>Approve</button>
        <button className="btn ghost" onClick={() => decide("rejected")}>Reject</button>
      </div>
      <ol className="audit">
        <AnimatePresence initial={false}>
          {[...view.audit].reverse().map((e) => (
            <motion.li key={`${e.at}-${e.action}-${e.actor}`} initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
              <span className="audit-dot" /><span><b>{e.action[0].toUpperCase() + e.action.slice(1)}</b> · {e.actor}<br /><span className="muted">{e.note ?? e.at}</span></span>
            </motion.li>
          ))}
        </AnimatePresence>
      </ol>
      <span className="muted small">The audit log only grows. The exported brief carries it.</span>
    </section>
  );
}

function Trace({ trace }: { trace: Record<string, unknown>[] }) {
  const calls = trace.filter((s) => s.kind === "tool");
  return (
    <section className="card pane trace">
      <h2 className="serif">How the agent read it</h2>
      <ol>
        {calls.map((s, i) => (
          <li key={i}><code>{String(s.name)}</code> <code className="muted">{String(s.arguments)}</code></li>
        ))}
      </ol>
    </section>
  );
}

export default function BriefPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const { data: view, error, setData } = useLoad<BriefView>(() => api.brief(id), [id]);
  const [sel, setSel] = useState<string>("");
  const [rerunning, setRerunning] = useState(false);
  useEffect(() => { if (view?.evidence_map?.default_key && !sel) setSel(view.evidence_map.default_key); }, [view, sel]);
  if (error) return <main className="wrap brief-page"><p role="alert">{error}</p><Link to="/cases">Back to the library</Link></main>;
  if (!view) return <main className="wrap brief-page muted">Loading the brief…</main>;
  const b = view.brief, s = b.summary;
  const conflicts = b.conflicts ?? [], therapyRows = b.therapy_rows ?? [];
  const rerun = async (system: "template" | "agent") => {
    setRerunning(true);
    try { const c = await api.rerun(view.case_id, system); nav(`/briefs/${c.run_id}`); } finally { setRerunning(false); }
  };
  const select = (k: string) => { setSel(k); };
  const headline = (h: typeof b.predictive, kind: string) => h && (
    <article className="card pane headline">
      <span className="eyebrow">{kind}</span>
      <h2 className="serif">{h.headline === "exact_evidence" ? "Exact evidence exists." : "No exact evidence."}</h2>
      <p>{h.sentence}</p>
    </article>
  );
  return (
    <main className="wrap brief-page">
      <motion.header className="brief-head" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.42, ease: [0.2, 0, 0, 1] }}>
        <p className="eyebrow">Evidence brief · {view.system.startsWith("agent") ? "agent" : "rules"} · CIViC {b.provenance.snapshot} · research use only</p>
        <h1 className="serif">{b.title}</h1>
        <div className="facts">
          {s.stage && <span>Stage {s.stage}</span>}{s.specimen && <span>{s.specimen}</span>}
          {s.alterations.flatMap((a) => a.containing).length > 0 && <span>In {s.alterations.flatMap((a) => a.containing).join(" · ")}</span>}
          {s.progressed_therapies.length > 0 && <span>Progressed on {s.progressed_therapies.join(", ")}</span>}
        </div>
      </motion.header>
      <div className="brief-layout">
        <div className="brief-main">
          <section className="card pane question">
            <span className="eyebrow">“{s.question.trim()}”</span>
            {b.status !== "brief" ? (
              <p className="serif q-answer">No brief: {b.status.replace("_", " ")}. {b.message}</p>
            ) : view.question_fact ? (
              <p className="serif q-answer">{view.question_fact}</p>
            ) : (
              <p className="serif q-answer">{b.predictive?.sentence}</p>
            )}
            {view.question_fact && view.evidence_map && (
              <button className="q-link" onClick={() => { const k = Object.keys(view.evidence_map!.explanations).find((x) => x.startsWith("group:") && view.question_fact!.includes(x.slice(6))); if (k) select(k); document.getElementById("map")?.scrollIntoView({ behavior: "smooth" }); }}>Show why in the map ↓</button>
            )}
          </section>
          {b.status === "brief" && <div className="pair">{headline(b.predictive, "Predictive · drug response")}{headline(b.prognostic, "Prognostic · outcome")}</div>}
          {conflicts.length > 0 && <p className="muted small">{conflicts.length} conflict{conflicts.length > 1 ? "s" : ""} in this brief, shown side by side in the map.</p>}
          {view.evidence_map && <MapView mp={view.evidence_map} sel={sel} onSelect={select} />}
          {therapyRows.length > 0 && (
            <details className="card pane">
              <summary className="summary">All {therapyRows.length} therapy rows, as a table</summary>
              <div className="tablewrap"><table className="data"><thead><tr><th>Therapy</th><th>Best level</th><th>Exact</th><th>Broader</th></tr></thead>
                <tbody>{therapyRows.map((r) => (
                  <tr key={r.therapies.join("+")}><td>{r.therapies.join(" + ")}</td><td>{r.best_level}</td>
                    <td>{r.exact.map((e) => `${e.eid} · ${e.significance.toLowerCase()}`).join(", ") || "—"}</td>
                    <td>{r.broader.map((e) => `${e.eid} · ${e.profile}`).join(", ") || "—"}</td></tr>
                ))}</tbody></table></div>
            </details>
          )}
          {view.trace && <Trace trace={view.trace} />}
        </div>
        <aside className="brief-rail">
          <Review view={view} onDone={setData} />
          <section className="rail-meta">
            <span>Case {view.case_id} · {view.system}</span>
            <a href={`/api/briefs/${view.run_id}/export`}>Export as JSON</a>
            <div className="rerun">
              <button className="btn ghost" disabled={rerunning} onClick={() => rerun("template")}>Run the rules again</button>
              <button className="btn ghost" disabled={rerunning} onClick={() => rerun("agent")}>Run the agent</button>
            </div>
            <span>A research tool. It summarizes published evidence for human review and does not recommend treatment.</span>
          </section>
        </aside>
      </div>
    </main>
  );
}
