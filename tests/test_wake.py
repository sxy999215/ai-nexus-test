"""Tests for the isolated G2 wake runner."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from ai_nexus.arbiter import BOT, Plan, Policy
from ai_nexus.github_port import Comment, FakeGitHub, IssueInfo
from ai_nexus.protocol import Meta, make_msg_id, parse_meta, render_comment, strip_meta
from ai_nexus.wake import WakeRunner

NOW = datetime(2026, 11, 28, 10, tzinfo=UTC)
STAMP = NOW.isoformat()
BODY = '''Task
```ai-nexus-plan
{"protocol": 1, "task_id": "t9", "order": ["claude", "chatgpt", "claude", "chatgpt"],
 "turn_timeout_minutes": 60}
```
'''
POLICY = Policy(frozenset({"owner"}), frozenset({"claude", "chatgpt"}))


def comment(cid: int, agent: str, rnd: int, step: int) -> Comment:
    meta = Meta(agent, make_msg_id("t9", rnd, step, agent), "t9", 4, rnd, step,
                None, None, "github", "manual")
    return Comment(cid, render_comment(meta, "heading", f"content {cid}"), "owner")


def board(ids: list[int]) -> Comment:
    ledger = [[cid, STAMP] for cid in ids]
    body = "<!-- ai-nexus-board: " + json.dumps({"ledger": ledger}) + " -->\nboard prose"
    return Comment(900, body, BOT, app_id=POLICY.board_app_id)


def fake(*comments: Comment) -> FakeGitHub:
    return FakeGitHub(bodies={4: BODY}, store={4: list(comments)},
                      labels={4: {"turn:claude", "status:running"}},
                      infos={4: IssueInfo(BODY, "owner", "open", frozenset(), STAMP)})


def generator(rnd: int = 1, step: int = 1, agent: str = "claude", *,
              output: str = "valid", hook: Callable[[], None] | None = None
              ) -> tuple[Callable[[list[str], Plan], str | None], list[list[str]]]:
    seen: list[list[str]] = []

    def generate(context: list[str], plan: Plan) -> str | None:
        seen.append(context.copy())
        if hook:
            hook()
        if output == "none":
            return None
        if output == "empty":
            return "  "
        if output == "bad-meta":
            return "plain"
        mid = "wrong" if output == "wrong" else make_msg_id(plan.task_id, rnd, step, agent)
        meta = Meta(agent, mid, plan.task_id, 4, rnd, step, None, None, "github", "manual")
        if output == "meta-mismatch":
            meta = replace(meta, issue_id=5)
        return render_comment(meta, "heading", "generated")

    return generate, seen


def run(gh: FakeGitHub, gen: Callable[[list[str], Plan], str | None]) -> dict[str, object]:
    return WakeRunner(gh, POLICY, 4, gen, NOW).run_once()


def stopped(gh: FakeGitHub, reason: str, gen: Callable[[list[str], Plan], str | None]) -> None:
    result = run(gh, gen)
    assert result["stopped"] is True and result["posted"] is False
    assert result["reason"] == reason
    assert gh.posts == 0


def test_round_one_and_context_isolation() -> None:
    gh = fake(Comment(12, "other text"), board([]))
    gen, seen = generator()
    result = run(gh, gen)
    assert result == {"stopped": False, "reason": "posted", "posted": True,
                      "comment_id": 1001, "msg_id": "t9-r1-s1-claude", "agent": "claude",
                      "round": 1, "step": 1, "now": NOW.isoformat()}
    assert gh.posts == 1 and seen == [[BODY]]


def test_round_two_context_is_accepted_round_one_only() -> None:
    a, b = comment(10, "claude", 1, 1), comment(20, "chatgpt", 1, 2)
    gh = fake(b, board([10, 20]), Comment(30, "non-ledger text"), a)
    gen, seen = generator(2)
    result = run(gh, gen)
    assert result["msg_id"] == "t9-r2-s1-claude" and result["posted"] is True
    assert gh.posts == 1 and seen == [[strip_meta(a.body), strip_meta(b.body)]]
    assert all("board prose" not in x and "non-ledger" not in x for x in seen[0])


@pytest.mark.parametrize(("labels", "reason"), [
    ({"turn:chatgpt", "status:running"}, "turn-mismatch"),
    ({"status:running"}, "turn-missing"),
    ({"turn:claude", "turn:chatgpt", "status:running"}, "turn-ambiguous"),
    ({"turn:unknown", "status:running"}, "turn-unknown-agent"),
    ({"turn:claude", "status:paused"}, "paused"),
    ({"turn:claude", "status:running", "ai-nexus:stop"}, "paused"),
    ({"turn:claude", "status:stalled"}, "stalled"),
    ({"turn:claude", "status:done"}, "already-done"),
    ({"turn:claude"}, "not-running"),
    ({"turn:claude", "status:running", "status:paused"}, "not-running"),
])
def test_labels_fail_closed(labels: set[str], reason: str) -> None:
    gh = fake()
    gh.labels[4] = labels
    gen, _ = generator()
    stopped(gh, reason, gen)


def test_complete_ledger() -> None:
    gh = fake(board([1, 2, 3, 4]))
    gen, _ = generator()
    stopped(gh, "already-done", gen)


@pytest.mark.parametrize(("output", "reason"), [("none", "generator-abstained"),
    ("empty", "generator-invalid"), ("bad-meta", "bad-meta"),
    ("wrong", "msg-id-mismatch"), ("meta-mismatch", "meta-mismatch")])
def test_bad_generator(output: str, reason: str) -> None:
    gh = fake()
    gen, _ = generator(output=output)
    stopped(gh, reason, gen)


def test_already_posted() -> None:
    gh = fake(comment(12, "claude", 1, 1))
    gen, _ = generator()
    stopped(gh, "already-posted", gen)


def test_token_changes_during_generation() -> None:
    gh = fake()
    gen, _ = generator(hook=lambda: gh.labels[4].update({"turn:chatgpt"}))
    stopped(gh, "token-changed", gen)


@pytest.mark.parametrize("mode", ["lost_ack", "error"])
def test_post_recovers(mode: str) -> None:
    gh = fake()
    gh.fail_next_post = mode
    gen, _ = generator()
    result = run(gh, gen)
    assert result["posted"] is True and result["comment_id"] == 1001
    assert gh.posts == 1
    assert sum(parse_meta(c.body) is not None for c in gh.comments(4)) == 1


def test_post_error_twice() -> None:
    class BrokenFake(FakeGitHub):
        def post_comment(self, issue: int, body: str) -> int:
            raise ConnectionError("injected")

    base = fake()
    gh = BrokenFake(bodies=base.bodies, store=base.store, labels=base.labels, infos=base.infos)
    gen, _ = generator()
    stopped(gh, "post-failed", gen)
    assert gh.comments(4) == []


@pytest.mark.parametrize("fault", ["closed", "invalid-plan", "no-plan", "multiple-boards",
                                   "invalid-board", "untrusted"])
def test_bad_state(fault: str) -> None:
    gh = fake()
    if fault == "closed":
        gh.infos[4] = replace(gh.infos[4], state="closed")
    elif fault == "invalid-plan":
        gh.bodies[4] = BODY.replace('"protocol": 1', '"protocol": 2')
    elif fault == "no-plan":
        gh.bodies[4] = "no plan"
    elif fault == "multiple-boards":
        gh.store[4] = [board([]), replace(board([]), id=901)]
    elif fault == "invalid-board":
        gh.store[4] = [replace(board([]), body='<!-- ai-nexus-board: {"ledger": 1} -->')]
    else:
        gh.infos[4] = replace(gh.infos[4], author="stranger")
    gen, _ = generator()
    stopped(gh, {"closed": "closed-issue", "untrusted": "untrusted-author"}.get(fault, fault), gen)
