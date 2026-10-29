"""SQLite store for the review workbench (Plan 06, D5).

Four tables: cases as entered, runs (one brief each), an audit log and agent jobs. The audit log is
append-only: triggers refuse UPDATE and DELETE, so every review decision stays on record. A run's
review state is read from its latest audit event, never stored separately, so it can't drift from
the log. Jobs are stored so an agent run in progress survives a page reload, and a restart closes
any job it interrupted instead of leaving a page polling forever (Plan 08).
"""

import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from variant.brief.model import Brief
from variant.cases import CaseFile

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    created TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL REFERENCES cases(id),
    system TEXT NOT NULL,
    created TEXT NOT NULL,
    status TEXT NOT NULL,
    cost_usd REAL NOT NULL DEFAULT 0,
    brief TEXT NOT NULL,
    trace TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    action TEXT NOT NULL CHECK (action IN ('created', 'approved', 'rejected')),
    actor TEXT NOT NULL,
    note TEXT
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(id),
    system TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('running', 'done', 'failed')),
    steps TEXT NOT NULL DEFAULT '[]',
    run_id INTEGER REFERENCES runs(id),
    error TEXT,
    created TEXT NOT NULL,
    updated TEXT NOT NULL
);
"""

INTERRUPTED = "The workbench restarted while this agent run was in progress. Run it again."

REVIEW_STATES = {"created": "pending", "approved": "approved", "rejected": "rejected"}


class ReviewNoteMissing(ValueError):
    pass


@dataclass(frozen=True)
class AuditEvent:
    at: str
    action: str
    actor: str
    note: str | None


@dataclass(frozen=True)
class RunRow:
    id: int
    case_id: str
    system: str
    created: str
    status: str
    cost_usd: float
    brief: Brief
    review_state: str
    trace: list[dict] | None


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "-".join(words[:4]) or "case"


class Store:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        # Agent jobs write from a worker thread and requests from another: one writer at a time.
        self.lock = threading.RLock()
        with self.lock, self.db:
            self.db.execute(
                "UPDATE jobs SET state = 'failed', error = ?, updated = ? WHERE state = 'running'",
                (INTERRUPTED, _now()),
            )

    # Cases

    def next_case_id(self, hint: str) -> str:
        count = self.db.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        return f"W{count + 1:03d}-{slug(hint)}"

    def add_case(self, case: CaseFile) -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO cases (id, created, body) VALUES (?, ?, ?)",
                (case.id, _now(), case.model_dump_json()),
            )

    def case(self, case_id: str) -> CaseFile | None:
        row = self.db.execute("SELECT body FROM cases WHERE id = ?", (case_id,)).fetchone()
        return CaseFile.model_validate_json(row["body"]) if row else None

    def cases(self) -> list[CaseFile]:
        rows = self.db.execute("SELECT body FROM cases ORDER BY created DESC, id DESC")
        return [CaseFile.model_validate_json(r["body"]) for r in rows]

    # Runs

    def add_run(
        self, brief: Brief, system: str, cost_usd: float = 0.0, trace: list[dict] | None = None
    ) -> int:
        with self.lock, self.db:
            cur = self.db.execute(
                "INSERT INTO runs (case_id, system, created, status, cost_usd, brief, trace) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    brief.case_id,
                    system,
                    _now(),
                    brief.status.value,
                    cost_usd,
                    brief.model_dump_json(),
                    json.dumps(trace) if trace is not None else None,
                ),
            )
            run_id = cur.lastrowid
            self._log(run_id, "created", "workbench", None)
        return run_id

    def run(self, run_id: int) -> RunRow | None:
        row = self.db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._run_row(row) if row else None

    def runs(self, case_id: str | None = None) -> list[RunRow]:
        if case_id is None:
            rows = self.db.execute("SELECT * FROM runs ORDER BY id DESC")
        else:
            rows = self.db.execute(
                "SELECT * FROM runs WHERE case_id = ? ORDER BY id DESC", (case_id,)
            )
        return [self._run_row(r) for r in rows]

    def latest_run(self, case_id: str) -> RunRow | None:
        runs = self.runs(case_id)
        return runs[0] if runs else None

    def _run_row(self, row: sqlite3.Row) -> RunRow:
        return RunRow(
            id=row["id"],
            case_id=row["case_id"],
            system=row["system"],
            created=row["created"],
            status=row["status"],
            cost_usd=row["cost_usd"],
            brief=Brief.model_validate_json(row["brief"]),
            review_state=REVIEW_STATES[self.history(row["id"])[-1].action],
            trace=json.loads(row["trace"]) if row["trace"] else None,
        )

    # Agent jobs

    def add_job(self, job_id: str, case_id: str, system: str) -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO jobs (id, case_id, system, state, created, updated) "
                "VALUES (?, ?, ?, 'running', ?, ?)",
                (job_id, case_id, system, _now(), _now()),
            )

    def add_job_step(self, job_id: str, step: str) -> None:
        with self.lock, self.db:
            row = self.db.execute("SELECT steps FROM jobs WHERE id = ?", (job_id,)).fetchone()
            steps = json.loads(row["steps"]) + [step]
            self.db.execute(
                "UPDATE jobs SET steps = ?, updated = ? WHERE id = ?",
                (json.dumps(steps), _now(), job_id),
            )

    def finish_job(self, job_id: str, run_id: int) -> None:
        with self.lock, self.db:
            self.db.execute(
                "UPDATE jobs SET state = 'done', run_id = ?, updated = ? WHERE id = ?",
                (run_id, _now(), job_id),
            )

    def fail_job(self, job_id: str, error: str) -> None:
        with self.lock, self.db:
            self.db.execute(
                "UPDATE jobs SET state = 'failed', error = ?, updated = ? WHERE id = ?",
                (error, _now(), job_id),
            )

    def job(self, job_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return {
            "job_id": row["id"],
            "case_id": row["case_id"],
            "state": row["state"],
            "steps": json.loads(row["steps"]),
            "run_id": row["run_id"],
            "error": row["error"],
        }

    def running_jobs(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM jobs WHERE state = 'running'").fetchone()[0]

    # Reviews and the audit log

    def review(self, run_id: int, decision: str, reviewer: str, note: str) -> None:
        if decision not in ("approved", "rejected"):
            raise ValueError(f"decision must be approved or rejected, not {decision!r}")
        if not reviewer.strip():
            raise ReviewNoteMissing("Add the reviewer's name.")
        if not note.strip():
            raise ReviewNoteMissing("Add a note saying why.")
        if self.run(run_id) is None:
            raise KeyError(run_id)
        with self.lock, self.db:
            self._log(run_id, decision, reviewer.strip(), note.strip())

    def history(self, run_id: int) -> list[AuditEvent]:
        rows = self.db.execute(
            "SELECT at, action, actor, note FROM audit WHERE run_id = ? ORDER BY id", (run_id,)
        )
        return [AuditEvent(r["at"], r["action"], r["actor"], r["note"]) for r in rows]

    def audit_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]

    def _log(self, run_id: int, action: str, actor: str, note: str | None) -> None:
        self.db.execute(
            "INSERT INTO audit (at, run_id, action, actor, note) VALUES (?, ?, ?, ?, ?)",
            (_now(), run_id, action, actor, note),
        )

    def export(self, run_id: int) -> dict:
        """The brief as JSON, with its review history attached (roadmap acceptance criteria)."""
        run = self.run(run_id)
        if run is None:
            raise KeyError(run_id)
        events = self.history(run_id)
        decided = [e for e in events if e.action != "created"]
        return {
            **json.loads(run.brief.model_dump_json()),
            "workbench": {
                "run_id": run.id,
                "system": run.system,
                "review_state": run.review_state,
                "review": (
                    {
                        "decision": decided[-1].action,
                        "reviewer": decided[-1].actor,
                        "note": decided[-1].note,
                        "at": decided[-1].at,
                    }
                    if decided
                    else None
                ),
                "audit": [e.__dict__ for e in events],
            },
        }
