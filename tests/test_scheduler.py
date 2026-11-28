"""Fake GitHub simulation; app identity fix-up below is test-only."""
from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import cast

import pytest

from ai_nexus.arbiter import BOT, Policy, run_issue
from ai_nexus.github_port import Comment, FakeGitHub, IssueInfo
from ai_nexus.protocol import Meta, parse_meta, strip_meta
from ai_nexus.scheduler import DiscussionStore, GitHubScheduler, QuotaExhaustedError

NOW = datetime(2026, 11, 28, 10, tzinfo=UTC)
APP_IDS = {"codex": 111, "other": 222}
POLICY = Policy(frozenset({"owner"}), frozenset(APP_IDS), {}, APP_IDS)
BODY = ('Task\n```ai-nexus-plan\n' + json.dumps({"protocol": 1, "task_id": "t9",
        "order": ["codex", "other"] * 3, "turn_timeout_minutes": 60}) + '\n```')

class FakeStore:
    def __init__(self) -> None:
        self.states: dict[str, dict[str, object]] = {}
        self.posted: set[str] = set()
        self.claims: dict[str, dict[str, object]] = {}
        self.attempts: dict[str, dict[str, object]] = {}
        self.availability: dict[str, dict[str, object]] = {}
        self.now = 0.0
        self.statuses: dict[str, str] = {}
        self.status_calls: list[tuple[str, str]] = []

    def claim(self, msg_id: str, owner: str, now: float, ttl_s: float) -> bool:
        old = self.claims.get(msg_id)
        if old is not None and now - cast(float, old["claimed_at"]) <= ttl_s:
            return False
        self.claims[msg_id] = {"owner": owner, "claimed_at": now}
        return True

    def release_claim(self, msg_id: str, owner: str) -> None:
        if msg_id in self.claims and self.claims[msg_id]["owner"] == owner:
            del self.claims[msg_id]

    def record_publish_attempt(self, msg_id: str, at: float) -> int:
        count = self.publish_attempts(msg_id) + 1
        self.attempts[msg_id] = {"count": count, "last_at": at}
        return count

    def publish_attempts(self, msg_id: str) -> int:
        return cast(int, self.attempts.get(msg_id, {}).get("count", 0))

    def last_publish_attempt(self, msg_id: str) -> float | None:
        return cast(float | None, self.attempts.get(msg_id, {}).get("last_at"))

    def set_agent_unavailable(
        self, agent: str, reason: str, unavailable_until: float | None = None
    ) -> None:
        self.availability[agent] = {"reason": reason, "until": unavailable_until}

    def is_agent_available(self, agent: str) -> bool:
        entry = self.availability.get(agent)
        if entry is None:
            return True
        until = cast(float | None, entry["until"])
        if until is not None and self.now >= until:
            del self.availability[agent]
            return True
        return False

    def clear_agent_unavailable(self, agent: str) -> None:
        self.availability.pop(agent, None)

    def mark_status(self, disc_id: str, status: str) -> None:
        self.status_calls.append((disc_id, status))
        self.statuses[disc_id] = status

    def save_discussion(self, state: dict[str, object]) -> None:
        self.states[cast(str, state["id"])] = copy.deepcopy(state)

    def load_discussion(self, disc_id: str) -> dict[str, object] | None:
        return copy.deepcopy(self.states.get(disc_id))

    def record_posted(self, msg_id: str, comment_id: int) -> None:
        self.posted.add(msg_id)

    def is_posted(self, msg_id: str) -> bool:
        return msg_id in self.posted

    def list_active(self) -> list[object]:
        return [copy.deepcopy(s) for s in self.states.values() if s["status"] == "active"]


class FakeAdapter:
    def __init__(self, name: str) -> None:
        self.name = name
        self.available = True
        self.raise_quota_once = False
        self.return_none_once = False
        self.flip_unavailable_on_none = False
        self.unavailable_reason = ""
        self.on_generate: Callable[[], None] | None = None
        self.calls: list[tuple[list[str], str, int]] = []

    def identity(self) -> str:
        return self.name

    def is_available(self) -> bool:
        return self.available

    def generate(self, context: list[str], task: str, timeout_s: int = 300) -> str | None:
        self.calls.append((context, task, timeout_s))
        if self.on_generate is not None:
            self.on_generate()
        if self.raise_quota_once:
            self.raise_quota_once = False
            raise QuotaExhaustedError()
        if self.return_none_once:
            self.return_none_once = False
            if self.flip_unavailable_on_none:
                self.available = False
                self.unavailable_reason = "quota"
            return None
        return f"<{self.name}> reply #{len(self.calls)}"


def make_gh() -> FakeGitHub:
    gh = FakeGitHub(bodies={4: BODY}, poster=BOT,
                    infos={4: IssueInfo(BODY, "owner", "open", frozenset(), NOW.isoformat())})
    run_issue(gh, 4, POLICY, NOW)
    gh.poster = "agent-simulation"
    return gh


def advance(gh: FakeGitHub) -> None:
    # Simulation only: real posts get their app identity from GitHub itself.
    fixed = []
    for c in gh.comments(4):
        meta = parse_meta(c.body)
        if meta is not None and c.author not in (BOT, "owner"):
            c = Comment(c.id, c.body, "owner", None, c.created_at, APP_IDS[meta.agent])
        fixed.append(c)
    gh.store[4] = fixed
    run_issue(gh, 4, POLICY, NOW)


def setup() -> tuple[GitHubScheduler, FakeGitHub, FakeStore, FakeAdapter, FakeAdapter]:
    gh, store = make_gh(), FakeStore()
    a, b = FakeAdapter("codex"), FakeAdapter("other")
    return GitHubScheduler(gh, [a, b], store, POLICY, [4]), gh, store, a, b


def item(scheduler: GitHubScheduler, issue: int = 4) -> dict[str, object]:
    result = scheduler.run_once()
    assert set(result) == {"action", "issues"}
    issues = cast(dict[int, dict[str, object]], result["issues"])
    assert set(issues[issue]) == {"issue", "action", "agent", "round", "step", "msg_id",
                                  "posted", "comment_id", "reason"}
    return issues[issue]


def agent_comments(gh: FakeGitHub) -> list[Comment]:
    return [c for c in gh.comments(4) if parse_meta(c.body) is not None]


def drive(scheduler: GitHubScheduler, gh: FakeGitHub, max_steps: int = 12) -> None:
    for _ in range(max_steps):
        scheduler.run_once()
        advance(gh)
        if gh.labels[4] == {"status:done"}:
            break


def test_three_rounds_via_github() -> None:
    s, gh, store, a, _ = setup()
    drive(s, gh)
    ids = [cast(Meta, parse_meta(c.body)).msg_id for c in agent_comments(gh)]
    expected = [f"t9-r{r}-s{n}-{agent}" for r in range(1, 4)
                for n, agent in enumerate(("codex", "other"), 1)]
    assert ids == expected and gh.labels[4] == {"status:done"}
    assert all(store.is_posted(mid) for mid in expected)
    assert len(a.calls) == 3


def test_already_posted_not_reposted() -> None:
    s, gh, _, a, _ = setup()
    assert item(s)["action"] == "posted"
    assert item(s)["action"] == "already-posted"
    assert len(agent_comments(gh)) == len(a.calls) == 1


def test_interleaved_claim_blocks_second_scheduler() -> None:
    s, gh, store, _, _ = setup()
    second_adapter = FakeAdapter("codex")
    second = GitHubScheduler(gh, [second_adapter], store, POLICY, [4], owner="sched-b")
    original = gh.post_comment
    seen: list[dict[str, object]] = []
    def post(issue: int, body: str) -> int:
        if not seen:
            seen.append(item(second))
        return original(issue, body)
    gh.post_comment = post  # type: ignore[method-assign]
    item(s)
    assert seen[0]["action"] == "already-claimed" and not second_adapter.calls
    assert len(agent_comments(gh)) == 1


def test_unavailable_adapter_skipped() -> None:
    s, _, _, a, b = setup()
    a.available = False
    assert item(s)["action"] == "adapter-unavailable"
    assert not a.calls and not b.calls
    a.available = True
    assert item(s)["posted"] is True


def test_quota_exhaustion_persistently_unavailable() -> None:
    s, gh, store, a, b = setup()
    a.raise_quota_once = True
    assert item(s)["action"] == "generator-abstained"
    assert not store.is_agent_available("codex")
    fresh = FakeAdapter("codex")
    assert item(GitHubScheduler(gh, [fresh, b], store, POLICY, [4]))["action"] == (
        "agent-unavailable-persistent")
    assert not fresh.calls


def test_stop_label_skips_and_resume() -> None:
    s, gh, _, a, _ = setup()
    gh.labels[4].add("ai-nexus:stop")
    assert item(s)["action"] == "paused" and not a.calls
    gh.labels[4].remove("ai-nexus:stop")
    advance(gh)
    assert item(s)["posted"] is True


def test_stop_during_generate_races() -> None:
    s, gh, _, a, _ = setup()
    a.on_generate = lambda: gh.labels[4].add("ai-nexus:stop")
    assert item(s)["action"] == "token-changed"
    assert not agent_comments(gh)


def test_attempt_cap_blocks_wake() -> None:
    s, _, store, a, _ = setup()
    for _ in range(3):
        store.record_publish_attempt("t9-r1-s1-codex", 0)
    assert item(s)["action"] == "attempts-exhausted" and not a.calls


def test_post_failed_records_attempt() -> None:
    s, gh, store, _, _ = setup()
    original = gh.post_comment
    def fail(issue: int, body: str) -> int:
        raise ConnectionError("injected")
    gh.post_comment = fail  # type: ignore[method-assign]
    assert item(s)["action"] == "post-failed"
    assert store.publish_attempts("t9-r1-s1-codex") == 1
    gh.post_comment = original  # type: ignore[method-assign]
    s.time_source = lambda: 2000000000
    assert item(s)["posted"] is True


def test_publish_backoff_defers_then_proceeds() -> None:
    s, _, store, _, _ = setup()
    store.record_publish_attempt("t9-r1-s1-codex", 1000)
    s.time_source = lambda: 1002
    assert item(s)["action"] == "publish-backoff"
    s.time_source = lambda: 1006
    assert item(s)["posted"] is True


@pytest.mark.parametrize("order", [["codex", "other"] * 4,
                                   ["codex", "codex", "other", "other"]])
def test_plan_validation(order: list[str]) -> None:
    s, gh, _, a, _ = setup()
    gh.bodies[4] = BODY.replace(json.dumps(["codex", "other"] * 3), json.dumps(order))
    assert item(s)["action"] == "plan-rejected" and not a.calls


def test_context_is_structured_and_attributed() -> None:
    s, gh, _, a, _ = setup()
    drive(s, gh, 3)
    assert a.calls[0][0] == [f"[user | issue-4] {BODY}"]
    first = agent_comments(gh)[:2]
    expected = []
    for c in first:
        meta = cast(Meta, parse_meta(c.body))
        expected.append(f"[{meta.agent} | {meta.msg_id}] {strip_meta(c.body)}")
    assert a.calls[1][0] == expected


def test_resume_after_restart() -> None:
    s, gh, store, a, b = setup()
    drive(s, gh, 2)
    drive(GitHubScheduler(gh, [a, b], store, POLICY, [4], owner="sched-b"), gh)
    ids = [cast(Meta, parse_meta(c.body)).msg_id for c in agent_comments(gh) if parse_meta(c.body)]
    assert len(ids) == len(set(ids)) == 6


def test_not_my_turn_skipped() -> None:
    s, gh, _, a, _ = setup()
    s.policy = Policy(frozenset({"owner"}), frozenset({"codex", "other", "claude"}))
    gh.bodies[4] = BODY.replace('"codex"', '"claude"')
    gh.labels[4] = {"turn:claude", "status:running"}
    assert item(s)["action"] == "not-my-turn" and not a.calls


def test_closed_issue_and_no_plan_skipped() -> None:
    s, gh, _, a, _ = setup()
    gh.infos[4] = replace(gh.infos[4], state="closed")
    assert item(s)["action"] == "closed-issue"
    gh.infos[4] = replace(gh.infos[4], state="open")
    gh.bodies[4] = "no plan"
    assert item(s)["action"] == "no-plan" and not a.calls


def test_two_issues_isolated() -> None:
    s, gh, _, _, _ = setup()
    s.issues = [4, 5]
    gh.bodies[5] = "no plan"
    gh.infos[5] = IssueInfo("no plan", "owner", "open", frozenset(), NOW.isoformat())
    result = s.run_once()
    issues = cast(dict[int, dict[str, object]], result["issues"])
    assert result["action"] == "posted" and issues[5]["action"] == "no-plan"


def test_run_forever_survives_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    s, gh, _, _, _ = setup()
    original = gh.issue_info
    calls = 0
    def info(issue: int) -> IssueInfo:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ConnectionError("injected")
        return original(issue)
    gh.issue_info = info  # type: ignore[method-assign]
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", sleeps.append)
    s.run_forever(poll_interval_s=0, max_iterations=3)
    assert len(sleeps) == 3 and all(delay > 0 for delay in sleeps)


def test_store_missing_claim_raises_loudly() -> None:
    s, _, _, _, _ = setup()
    class OldStore:
        def is_posted(self, msg_id: str) -> bool:
            return False
    s.store = cast(DiscussionStore, OldStore())
    with pytest.raises(RuntimeError, match="claim"):
        s._wake_issue(4)
    assert "claim" in str(item(s)["reason"])


def test_real_store_availability_gap(tmp_path: object) -> None:
    from pathlib import Path
    from ai_nexus.discussion_store import DiscussionStore as RealStore
    store = RealStore(cast(Path, tmp_path) / "store.db")
    store.set_agent_unavailable("codex", "quota")
    assert not store.is_agent_available("codex")
    store.clear_agent_unavailable("codex")
    assert store.is_agent_available("codex")
    s, _, _, _, _ = setup()
    s.store = cast(DiscussionStore, store)
    with pytest.raises(RuntimeError, match="claim"):
        s._wake_issue(4)


def test_poll_interval_default_300(monkeypatch: pytest.MonkeyPatch) -> None:
    s, _, _, _, _ = setup()
    s.issues = []
    sleeps: list[float] = []
    monkeypatch.setattr("time.sleep", sleeps.append)
    s.run_forever(max_iterations=2)
    assert sleeps == [300, 300]
