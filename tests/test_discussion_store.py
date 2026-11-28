import sqlite3
from pathlib import Path
from typing import Any

import pytest

from ai_nexus.discussion_store import DiscussionStore


def test_roundtrip_and_posted(tmp_path: Path) -> None:
    store = DiscussionStore(tmp_path / "db")
    state = {"disc_id": "one", "nickname": "中文", "nested": {"value": 1}}
    store.save_discussion(state)
    assert store.load_discussion("one") == state
    store.record_posted("msg", 1)
    store.record_posted("msg", 2)
    assert store.is_posted("msg")
    assert store.db.execute("SELECT comment_id FROM posted").fetchone()[0] == 1


def test_status_and_pending(tmp_path: Path) -> None:
    store = DiscussionStore(tmp_path / "db")
    state: dict[str, Any] = {"disc_id": "one", "order": ["claude", "chatgpt"], "max_rounds": 2}
    store.save_discussion(state)
    store.save_discussion({"disc_id": "two"})
    store.save_discussion({"disc_id": "three"})
    store.mark_status("three", "completed")
    assert len(store.list_active()) == 2
    with pytest.raises(KeyError):
        store.mark_status("missing", "paused")
    with pytest.raises(ValueError):
        store.mark_status("one", "invalid")
    assert store.next_pending_turn("one") == (1, 1, "claude")
    state["completed"] = [{"round": 1, "step": 1, "agent": "claude"}]
    store.save_discussion(state)
    assert store.next_pending_turn("one") == (1, 2, "chatgpt")
    state["completed"] = [
        {"round": r, "step": s, "agent": a} for r in (1, 2) for s, a in enumerate(state["order"], 1)
    ]
    store.save_discussion(state)
    assert store.next_pending_turn("one") is None
    state["posted"] = state.pop("completed")[:1]
    store.save_discussion(state)
    assert store.next_pending_turn("one") == (1, 2, "chatgpt")
    store.mark_status("one", "paused")
    assert store.next_pending_turn("one") is None
    assert store.next_pending_turn("missing") is None


def test_recovery_and_invalid_data(tmp_path: Path) -> None:
    path = tmp_path / "db"
    store = DiscussionStore(path)
    store.save_discussion({"disc_id": "committed"})
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("INSERT INTO discussions VALUES ('lost', '{}', 'active', 0)")
    connection.close()
    reopened = DiscussionStore(path)
    assert reopened.load_discussion("committed") == {"disc_id": "committed"}
    assert reopened.load_discussion("lost") is None
    reopened.save_discussion({"disc_id": "new"})
    assert reopened.load_discussion("new") == {"disc_id": "new"}
    with pytest.raises(ValueError):
        reopened.save_discussion({})
    reopened.db.execute("INSERT INTO discussions VALUES ('bad', '{', 'active', 0)")
    with pytest.raises(ValueError):
        reopened.load_discussion("bad")


def test_agent_availability_persistence_and_expiry(tmp_path: Path) -> None:
    import time

    path = tmp_path / "db"
    store = DiscussionStore(path)
    store.set_agent_unavailable("codex", "quota")
    assert not store.is_agent_available("codex")
    assert store.db.execute(
        "SELECT reason FROM agent_availability WHERE agent=?", ("codex",)
    ).fetchone() == ("quota",)
    store.db.close()
    store = DiscussionStore(path)
    assert not store.is_agent_available("codex")
    store.clear_agent_unavailable("codex")
    store.clear_agent_unavailable("missing")
    store.db.close()
    store = DiscussionStore(path)
    assert store.is_agent_available("codex")
    store.set_agent_unavailable("codex", "retry", time.time() + 3600)
    assert not store.is_agent_available("codex")
    store.set_agent_unavailable("codex", "retry", time.time() - 10)
    assert store.is_agent_available("codex")
    assert store.db.execute("SELECT 1 FROM agent_availability").fetchone() is None
    with pytest.raises(ValueError):
        store.set_agent_unavailable("", "reason")
