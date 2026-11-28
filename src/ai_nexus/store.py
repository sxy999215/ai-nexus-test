"""SQLite scheduler store: the single source of truth for task state.

GitHub labels only mirror this state for humans. Every claim and every
lease-guarded write runs in a transaction, so one step has at most one valid
lease and writes from an expired or replaced lease are rejected.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .protocol import make_msg_id
from .workflow import PlanStep

DONE_STEP_STATES = ("HANDOFF", "CANCELLED")
LEASED_STATES = ("CLAIMED", "RUNNING", "RESULT_SAVED", "PUBLISHED", "UNKNOWN")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    issue_id INTEGER NOT NULL,
    state TEXT NOT NULL,
    max_messages INTEGER NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
    task_id TEXT NOT NULL REFERENCES tasks(task_id),
    seq INTEGER NOT NULL,
    round INTEGER NOT NULL,
    step INTEGER NOT NULL,
    agent TEXT NOT NULL,
    mode TEXT NOT NULL,
    heading TEXT NOT NULL,
    msg_id TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL,
    lease_id TEXT,
    lease_owner TEXT,
    lease_expires_at REAL,
    attempts INTEGER NOT NULL DEFAULT 0,
    model_calls INTEGER NOT NULL DEFAULT 0,
    result_text TEXT,
    comment_id INTEGER UNIQUE,
    PRIMARY KEY (task_id, seq)
);
CREATE TABLE IF NOT EXISTS messages (
    msg_id TEXT PRIMARY KEY,
    github_comment_id INTEGER UNIQUE,
    chat_message_id TEXT UNIQUE,
    origin TEXT NOT NULL,
    task_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    task_id TEXT NOT NULL,
    seq INTEGER,
    from_state TEXT,
    to_state TEXT,
    detail TEXT
);
"""


class StaleLease(Exception):
    """The lease expired or was replaced; the write was rejected."""


@dataclass(frozen=True)
class Lease:
    lease_id: str
    task_id: str
    seq: int
    state_at_claim: str
    expires_at: float


@dataclass(frozen=True)
class Step:
    task_id: str
    seq: int
    round: int
    step: int
    agent: str
    mode: str
    heading: str
    msg_id: str
    state: str
    lease_id: str | None
    lease_expires_at: float | None
    result_text: str | None
    comment_id: int | None


class Store:
    def __init__(self, path: str | Path) -> None:
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)

    # ---- helpers -------------------------------------------------------
    def _log(self, now: float, task_id: str, seq: int | None,
             from_state: str | None, to_state: str | None, detail: str = "") -> None:
        self.db.execute(
            "INSERT INTO events(ts, task_id, seq, from_state, to_state, detail)"
            " VALUES (?,?,?,?,?,?)",
            (now, task_id, seq, from_state, to_state, detail),
        )

    def _current_row(self, task_id: str) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM steps WHERE task_id=? AND state NOT IN (?,?)"
            " ORDER BY seq LIMIT 1",
            (task_id, *DONE_STEP_STATES),
        ).fetchone()
        return row

    @staticmethod
    def _to_step(row: sqlite3.Row) -> Step:
        return Step(**{k: row[k] for k in Step.__dataclass_fields__})

    # ---- tasks ---------------------------------------------------------
    def create_task(self, task_id: str, issue_id: int, plan: list[PlanStep],
                    now: float) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(
                "INSERT INTO tasks VALUES (?,?,?,?,?,?)",
                (task_id, issue_id, "RUNNING", len(plan), now, now),
            )
            for p in plan:
                self.db.execute(
                    "INSERT INTO steps(task_id, seq, round, step, agent, mode, heading,"
                    " msg_id, state) VALUES (?,?,?,?,?,?,?,?,?)",
                    (task_id, p.seq, p.round, p.step, p.agent, p.mode, p.heading,
                     make_msg_id(task_id, p.round, p.step, p.agent), "PENDING"),
                )
            self._log(now, task_id, None, None, "RUNNING", f"issue #{issue_id}")

    def task(self, task_id: str) -> sqlite3.Row:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(task_id)
        return row

    def set_task_state(self, task_id: str, state: str, now: float, detail: str = "") -> None:
        with self.db:
            old = self.task(task_id)["state"]
            self.db.execute("UPDATE tasks SET state=?, updated_at=? WHERE task_id=?",
                            (state, now, task_id))
            self._log(now, task_id, None, old, state, detail)

    def current_step(self, task_id: str) -> Step | None:
        row = self._current_row(task_id)
        return None if row is None else self._to_step(row)

    def step(self, task_id: str, seq: int) -> Step:
        row = self.db.execute("SELECT * FROM steps WHERE task_id=? AND seq=?",
                              (task_id, seq)).fetchone()
        return self._to_step(row)

    def steps(self, task_id: str) -> list[Step]:
        rows = self.db.execute("SELECT * FROM steps WHERE task_id=? ORDER BY seq",
                               (task_id,)).fetchall()
        return [self._to_step(r) for r in rows]

    def tasks_waiting_for(self, agent: str) -> list[str]:
        rows = self.db.execute("SELECT task_id FROM tasks WHERE state='RUNNING'").fetchall()
        waiting = []
        for r in rows:
            cur = self.current_step(r["task_id"])
            if cur is not None and cur.agent == agent:
                waiting.append(r["task_id"])
        return waiting

    # ---- leases --------------------------------------------------------
    def claim(self, task_id: str, agent: str, owner: str, now: float,
              ttl: float = 300.0) -> Lease | None:
        """Atomically take the lease for the task's current step, or return None."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.task(task_id)["state"] != "RUNNING":
                return None
            row = self._current_row(task_id)
            if row is None or row["agent"] != agent or row["state"] == "FAILED":
                return None
            state = row["state"]
            held = state in LEASED_STATES and (row["lease_expires_at"] or 0) > now
            if held:
                return None
            new_state = state
            if state in ("PENDING", "CLAIMED"):
                new_state = "CLAIMED"
            elif state == "RUNNING":
                # The model may or may not have answered; we cannot know.
                new_state = "UNKNOWN"
            lease = Lease(uuid.uuid4().hex[:12], task_id, row["seq"], new_state, now + ttl)
            self.db.execute(
                "UPDATE steps SET state=?, lease_id=?, lease_owner=?, lease_expires_at=?,"
                " attempts=attempts+1 WHERE task_id=? AND seq=?",
                (new_state, lease.lease_id, owner, lease.expires_at, task_id, row["seq"]),
            )
            self._log(now, task_id, row["seq"], state, new_state,
                      f"claim lease={lease.lease_id} owner={owner}")
            return lease

    def _guarded(self, lease: Lease, now: float, allowed: tuple[str, ...],
                 to_state: str, detail: str, *, on_success: Callable[[], None] | None = None,
                 **fields: object) -> None:
        sets = ", ".join([f"{k}=?" for k in fields] + ["state=?"])
        params = [*fields.values(), to_state, lease.task_id, lease.seq,
                  lease.lease_id, now]
        marks = ",".join("?" * len(allowed))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT state FROM steps WHERE task_id=? AND seq=?",
                                  (lease.task_id, lease.seq)).fetchone()
            cur = self.db.execute(
                f"UPDATE steps SET {sets} WHERE task_id=? AND seq=? AND lease_id=?"
                f" AND lease_expires_at>? AND state IN ({marks})",
                (*params, *allowed),
            )
            if cur.rowcount == 1:
                self._log(now, lease.task_id, lease.seq, row["state"], to_state, detail)
                if on_success is not None:
                    on_success()
        if cur.rowcount != 1:
            with self.db:
                self._log(now, lease.task_id, lease.seq, row["state"], None,
                          f"REJECTED stale lease={lease.lease_id} want={to_state}")
            raise StaleLease(f"lease {lease.lease_id} rejected for {to_state}")

    def load_lease(self, task_id: str, lease_id: str) -> Lease:
        """Rebuild a lease held by this executor (for the step-by-step CLI)."""
        row = self.db.execute("SELECT * FROM steps WHERE task_id=? AND lease_id=?",
                              (task_id, lease_id)).fetchone()
        if row is None:
            raise StaleLease(f"lease {lease_id} is not current")
        return Lease(lease_id, task_id, row["seq"], row["state"], row["lease_expires_at"])

    def recover_published(self, lease: Lease, comment_id: int, text: str,
                          now: float) -> None:
        """A comment with this step's msg_id already exists: adopt it, no model call."""
        step = self.step(lease.task_id, lease.seq)
        def insert_message() -> None:
            self.db.execute(
                "INSERT OR IGNORE INTO messages(msg_id, github_comment_id, origin, task_id)"
                " VALUES (?,?,?,?)",
                (step.msg_id, comment_id, "github", lease.task_id),
            )
        self._guarded(lease, now, LEASED_STATES, "PUBLISHED",
                      f"recovered existing comment_id={comment_id}",
                      on_success=insert_message, comment_id=comment_id,
                      result_text=step.result_text or text)

    def heartbeat(self, lease: Lease, now: float, ttl: float = 300.0) -> Lease:
        state = self.step(lease.task_id, lease.seq).state
        new = Lease(lease.lease_id, lease.task_id, lease.seq, lease.state_at_claim, now + ttl)
        self._guarded(lease, now, LEASED_STATES, state, "heartbeat",
                      lease_expires_at=new.expires_at)
        return new

    def mark_running(self, lease: Lease, now: float) -> None:
        self._guarded(lease, now, ("CLAIMED",), "RUNNING", "model call start")

    def save_result(self, lease: Lease, text: str, now: float, model_called: bool) -> None:
        calls = step_model_calls(self, lease) + (1 if model_called else 0)
        self._guarded(lease, now, ("RUNNING", "UNKNOWN"), "RESULT_SAVED",
                      f"result saved ({len(text)} chars)",
                      result_text=text, model_calls=calls)

    def mark_published(self, lease: Lease, comment_id: int, now: float,
                       origin: str = "github") -> None:
        step = self.step(lease.task_id, lease.seq)
        def insert_message() -> None:
            self.db.execute(
                "INSERT OR IGNORE INTO messages(msg_id, github_comment_id, origin, task_id)"
                " VALUES (?,?,?,?)",
                (step.msg_id, comment_id, origin, lease.task_id),
            )
        self._guarded(lease, now, ("RESULT_SAVED", "UNKNOWN"), "PUBLISHED",
                      f"comment_id={comment_id}", on_success=insert_message, comment_id=comment_id)

    def handoff(self, lease: Lease, now: float) -> str | None:
        """Finish the step. Returns the next agent, or None when the task completed."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT state FROM steps WHERE task_id=? AND seq=?",
                                  (lease.task_id, lease.seq)).fetchone()
            cur = self.db.execute(
                "UPDATE steps SET state='HANDOFF', lease_id=NULL, lease_expires_at=NULL"
                " WHERE task_id=? AND seq=? AND lease_id=? AND lease_expires_at>?"
                " AND state IN (?)", (lease.task_id, lease.seq, lease.lease_id, now, "PUBLISHED"))
            if cur.rowcount == 1:
                self._log(now, lease.task_id, lease.seq, row["state"], "HANDOFF", "handoff")
                nxt = self._current_row(lease.task_id)
                if nxt is None:
                    old = self.task(lease.task_id)["state"]
                    self.db.execute("UPDATE tasks SET state=?, updated_at=? WHERE task_id=?",
                                    ("COMPLETED", now, lease.task_id))
                    self._log(now, lease.task_id, None, old, "COMPLETED", "all steps handed off")
                    return None
                return str(nxt["agent"])
        with self.db:
            self._log(now, lease.task_id, lease.seq, row["state"], None,
                      f"REJECTED stale lease={lease.lease_id} want=HANDOFF")
        raise StaleLease(f"lease {lease.lease_id} rejected for HANDOFF")

    def release_unknown(self, lease: Lease, now: float) -> None:
        """Leave an UNKNOWN step for a human; nobody re-calls the model on their own."""
        self._guarded(lease, now, ("UNKNOWN",), "UNKNOWN", "needs human: retry or skip",
                      lease_id=None, lease_expires_at=None)

    def fail(self, lease: Lease, now: float, reason: str) -> None:
        self._guarded(lease, now, LEASED_STATES, "FAILED", reason,
                      lease_id=None, lease_expires_at=None)

    # ---- human takeover -------------------------------------------------
    def human_resolve(self, task_id: str, seq: int, action: str, now: float) -> None:
        """action: 'retry' puts the step back to PENDING, 'skip' cancels it."""
        to_state = {"retry": "PENDING", "skip": "CANCELLED"}[action]
        with self.db:
            row = self.db.execute("SELECT state FROM steps WHERE task_id=? AND seq=?",
                                  (task_id, seq)).fetchone()
            self.db.execute(
                "UPDATE steps SET state=?, lease_id=NULL, lease_expires_at=NULL"
                " WHERE task_id=? AND seq=?",
                (to_state, task_id, seq),
            )
            self._log(now, task_id, seq, row["state"], to_state, f"human {action}")
        if action == "skip" and self.current_step(task_id) is None:
            self.set_task_state(task_id, "COMPLETED", now, "completed after skip")

    def events(self, task_id: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM events WHERE task_id=? ORDER BY id",
                               (task_id,)).fetchall()


def step_model_calls(store: Store, lease: Lease) -> int:
    row = store.db.execute("SELECT model_calls FROM steps WHERE task_id=? AND seq=?",
                           (lease.task_id, lease.seq)).fetchone()
    return int(row["model_calls"])
