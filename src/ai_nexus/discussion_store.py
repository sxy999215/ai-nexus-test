"""Crash-safe discussions: WAL, synchronous=FULL, and single transaction commits.

The posted table is an idempotent deduplication ledger. State has disc_id, order
(a list of agents), max_rounds (default 2), and completed slot dictionaries with
round, step, and agent; posted is an alias for completed.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class DiscussionStore:
    def __init__(self, path: str | Path) -> None:
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS discussions (disc_id TEXT PRIMARY KEY, "
            "state_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', "
            "updated_at REAL NOT NULL)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS posted (msg_id TEXT PRIMARY KEY, "
            "comment_id INTEGER NOT NULL, posted_at REAL NOT NULL)"
        )

    def save_discussion(self, state: dict[str, Any]) -> None:
        disc_id = state.get("disc_id")
        if not isinstance(disc_id, str) or not disc_id:
            raise ValueError("disc_id must be a nonempty string")
        data = json.dumps(state, sort_keys=True, ensure_ascii=False)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(
                "INSERT OR REPLACE INTO discussions VALUES (?, ?, "
                "COALESCE((SELECT status FROM discussions WHERE disc_id=?), 'active'), ?)",
                (disc_id, data, disc_id, time.time()),
            )

    def load_discussion(self, disc_id: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT state_json FROM discussions WHERE disc_id=?", (disc_id,))
        value = row.fetchone()
        if value is None:
            return None
        result: dict[str, Any] = json.loads(value[0])
        return result

    def record_posted(self, msg_id: str, comment_id: int) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(
                "INSERT OR IGNORE INTO posted VALUES (?, ?, ?)", (msg_id, comment_id, time.time())
            )

    def is_posted(self, msg_id: str) -> bool:
        return (
            self.db.execute("SELECT 1 FROM posted WHERE msg_id=?", (msg_id,)).fetchone() is not None
        )

    def list_active(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT state_json FROM discussions WHERE status='active' ORDER BY updated_at"
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def mark_status(self, disc_id: str, status: str) -> None:
        if status not in {"active", "paused", "completed", "cancelled", "stalled"}:
            raise ValueError("invalid status")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cursor = self.db.execute(
                "UPDATE discussions SET status=?, updated_at=? WHERE disc_id=?",
                (status, time.time(), disc_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(disc_id)

    def next_pending_turn(self, disc_id: str) -> tuple[int, int, str] | None:
        row = self.db.execute(
            "SELECT state_json FROM discussions WHERE disc_id=? AND status='active'", (disc_id,)
        ).fetchone()
        if row is None:
            return None
        state = json.loads(row[0])
        completed = state.get("completed", state.get("posted", []))
        for round_no in range(1, state.get("max_rounds", 2) + 1):
            for step, agent in enumerate(state.get("order", []), 1):
                if {"round": round_no, "step": step, "agent": agent} not in completed:
                    return round_no, step, agent
        return None
