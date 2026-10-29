import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { motion } from "motion/react";
import { api, queueChanged, type Created, type Job } from "../api/client";

/**
 * Follows a run to its brief. Rules runs finish in the request; agent runs come back as a job,
 * polled here until the brief exists, with each tool call shown as it happens (F-17).
 */
export function useRun() {
  const nav = useNavigate();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!job || job.state !== "running") return;
    const t = window.setTimeout(() => {
      api.job(job.job_id).then((j) => {
        setJob(j);
        if (j.state === "done" && j.run_id != null) { queueChanged(); nav(`/briefs/${j.run_id}`); }
        if (j.state === "failed") setError(j.error ?? "The agent run failed.");
      }).catch((err) => setError((err as Error).message));
    }, 700);
    return () => window.clearTimeout(t);
  }, [job, nav]);

  const follow = (created: Created) => {
    setError(null);
    if (created.job_id) {
      setJob({ job_id: created.job_id, case_id: created.case_id, state: "running", steps: [] });
    } else {
      queueChanged();
      nav(`/briefs/${created.run_id}`);
    }
  };
  const running = job?.state === "running" && !error;
  return { job, error, setError, follow, running };
}

export function JobPanel({ job }: { job: Job | null }) {
  if (!job || job.state !== "running") return null;
  return (
    <div className="job" role="status" aria-live="polite">
      <div className="job-head"><span className="spinner" aria-hidden="true" /><b>The agent is working</b><span className="muted">usually about 30 seconds</span></div>
      <ol className="job-steps">
        {job.steps.length === 0 && <li className="muted">Starting…</li>}
        {job.steps.map((s, i) => (
          <motion.li key={i} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}>{s}</motion.li>
        ))}
      </ol>
    </div>
  );
}
