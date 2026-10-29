import { Link } from "react-router";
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
              <td className="mono">{r.case_id}</td><td>{r.status.replace("_", " ")}</td>
              <td>{r.system.startsWith("agent") ? "agent" : "rules"}{r.cost_usd ? ` · $${r.cost_usd.toFixed(4)}` : ""}</td>
              <td><span className={`pill state-${r.review_state}`}>{r.review_state}</span></td><td className="muted">{r.created}</td>
            </motion.tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ListPage({ title, lede, load, empty }: { title: string; lede: string; load: () => Promise<RunRow[]>; empty: string }) {
  const { data, error } = useLoad(load, []);
  return (
    <main className="wrap" style={{ paddingTop: 40, paddingBottom: 72, display: "flex", flexDirection: "column", gap: 24 }}>
      <div><h1 className="serif" style={{ fontSize: "clamp(32px, 5vw, 44px)" }}>{title}</h1><p className="muted" style={{ marginTop: 8 }}>{lede}</p></div>
      {error ? <p role="alert">{error}</p> : data ? <Table rows={data} empty={empty} /> : <p className="muted">Loading…</p>}
    </main>
  );
}

export const LibraryPage = () => <ListPage title="Library" lede="Every saved case, with its latest brief." load={api.library} empty="No cases yet." />;
export const QueuePage = () => <ListPage title="Review queue" lede="Briefs waiting for a decision. Approving or rejecting needs a note." load={api.queue} empty="Nothing is waiting." />;
