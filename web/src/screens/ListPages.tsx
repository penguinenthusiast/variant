import { Link, useSearchParams } from "react-router";
import { motion } from "motion/react";
import { api, type RunRow } from "../api/client";
import { useLoad } from "../useLoad";

function Table({ rows, empty }: { rows: RunRow[]; empty: string }) {
  if (!rows.length) return <p className="muted">{empty} <Link to="/cases/new">Enter a case.</Link></p>;
  return (
    <div className="card tablewrap">
      <table className="data">
        <thead><tr><th>Brief</th><th>Case</th><th>Status</th><th>System</th><th>Review</th><th>Created</th></tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <motion.tr key={r.run_id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.03, duration: 0.24 }}>
              <td><Link to={`/briefs/${r.run_id}`}>{r.title}</Link></td>
              <td className="mono">{r.case_id}</td><td>{label(r.status)}</td>
              <td>{r.system.startsWith("agent") ? "agent" : "rules"}{r.cost_usd ? ` · $${r.cost_usd.toFixed(4)}` : ""}</td>
              <td><span className={`pill state-${r.review_state}`}>{r.review_state}</span></td><td className="muted">{r.created}</td>
            </motion.tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const label = (s: string) => (s === "brief" ? "Brief built" : s[0].toUpperCase() + s.slice(1).replace(/_/g, " "));

/** Filter chips by brief status and review state, kept in the URL (F-22). */
function Filters({ rows, on, set }: { rows: RunRow[]; on: string; set: (v: string) => void }) {
  const keys = [...new Set(rows.flatMap((r) => [r.status, r.review_state]))];
  if (rows.length < 2 || keys.length < 2) return null;
  const n = (k: string) => rows.filter((r) => r.status === k || r.review_state === k).length;
  return (
    <div className="filters" role="group" aria-label="Filter the list">
      <button type="button" className={`chip ${on ? "na" : "exact sel"}`} aria-pressed={!on} onClick={() => set("")}>All · {rows.length}</button>
      {keys.map((k) => (
        <button key={k} type="button" className={`chip ${on === k ? "exact sel" : "na"}`} aria-pressed={on === k} onClick={() => set(on === k ? "" : k)}>{label(k)} · {n(k)}</button>
      ))}
    </div>
  );
}

function ListPage({ title, lede, load, empty, filter }: { title: string; lede: string; load: () => Promise<RunRow[]>; empty: string; filter?: boolean }) {
  const { data, error } = useLoad(load, []);
  const [params, setParams] = useSearchParams();
  const on = params.get("status") ?? "";
  const set = (v: string) => setParams(v ? { status: v } : {}, { replace: true });
  const rows = data?.filter((r) => !on || r.status === on || r.review_state === on);
  return (
    <main id="main" className="wrap" style={{ paddingTop: 40, paddingBottom: 72, display: "flex", flexDirection: "column", gap: 24 }}>
      <div><h1 className="serif" style={{ fontSize: "clamp(32px, 5vw, 44px)" }}>{title}</h1><p className="muted" style={{ marginTop: 8 }}>{lede}</p></div>
      {filter && data && <Filters rows={data} on={on} set={set} />}
      {error ? <p role="alert">{error}</p> : rows ? <Table rows={rows} empty={on ? "Nothing matches this filter." : empty} /> : <p className="muted">Loading…</p>}
    </main>
  );
}

export const LibraryPage = () => <ListPage title="Library" lede="Every saved case, with its latest brief." load={api.library} empty="No cases yet." filter />;
export const QueuePage = () => <ListPage title="Review queue" lede="Briefs waiting for a decision. Approving or rejecting needs a note." load={api.queue} empty="Nothing is waiting." />;
