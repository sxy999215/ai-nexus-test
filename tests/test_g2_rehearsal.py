"""这是 Fake 演练（REHEARSAL），只证明演练逻辑，不等于真实验证、不等于 G2 通过。"""

from datetime import UTC, datetime, timedelta

import pytest

from ai_nexus.arbiter import (
    BOT, STOP_LABEL, Plan, Policy, arbitrate, find_board, parse_plan, run_issue,
)
from ai_nexus.github_port import Comment, FakeGitHub, IssueInfo, PostLostAck
from ai_nexus.protocol import Meta, render_comment

T0 = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)
POLICY = Policy(frozenset({"owner"}), frozenset({"claude", "chatgpt", "muse"}), {},
                {"claude": 2853652, "chatgpt": 1144995})
BODY = '''```ai-nexus-plan
{"protocol": 1, "task_id": "t9", "order": ["claude", "chatgpt", "claude", "chatgpt"],
 "turn_timeout_minutes": 60}
```'''
parsed_plan = parse_plan(BODY, POLICY)
assert parsed_plan is not None
PLAN: Plan = parsed_plan
SLOTS = [("claude", 1, 1), ("chatgpt", 1, 2), ("claude", 2, 1), ("chatgpt", 2, 2)]


def ts(minute: int) -> str:
    return (T0 + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z")


def msg(cid: int, index: int, minute: int = 0) -> Comment:
    agent, rnd, step = SLOTS[index]
    meta = Meta(agent, PLAN.expected_msg_id(index), "t9", 4, rnd, step,
                PLAN.expected_msg_id(index - 1) if index else None,
                SLOTS[index + 1][0] if index < 3 else None, "github", "manual")
    return Comment(cid, render_comment(meta, "演练", "正文"), "owner", None, ts(minute),
                   {"claude": 2853652, "chatgpt": 1144995}[agent])


def fake() -> FakeGitHub:
    return FakeGitHub(bodies={4: BODY}, poster=BOT,
                      infos={4: IssueInfo(BODY, "owner", "open", frozenset(), ts(0))},
                      clock=ts(0))


def run(gh: FakeGitHub, minute: int) -> dict[str, object]:
    gh.clock = ts(minute)
    return run_issue(gh, 4, POLICY, T0 + timedelta(minutes=minute))


def test_rehearsal_rotation_four_slots() -> None:
    gh = fake()
    for i in range(4):
        comment = msg(10 + i, i, i + 1)
        gh.store.setdefault(4, []).append(comment)
        result = run(gh, i + 1)
        assert result["rejected"] == {}
        assert result["ledger"] == [(10 + j, ts(j + 1)) for j in range(i + 1)]
        assert comment.created_at == gh.clock and comment.id == 10 + i
        assert (comment.author, comment.app_id) == ("owner", [2853652, 1144995][i % 2])
        elapsed = (datetime.fromisoformat(gh.clock.replace("Z", "+00:00")) -
                   datetime.fromisoformat(comment.created_at.replace("Z", "+00:00")))
        assert elapsed.total_seconds() / 60 == 0
    assert result["labels"] == ["status:done"]


def test_rehearsal_duplicate_first_only() -> None:
    gh = fake()
    gh.store[4] = [msg(10, 0), msg(11, 0)]
    result = run(gh, 1)
    assert result["ledger"] == [(10, ts(0))]
    rejected = result["rejected"]
    assert isinstance(rejected, dict) and 11 in rejected and len(rejected) == 1
    assert len([c for c in gh.comments(4) if c.author == "owner"]) == 2
    assert gh.posts == 1


def test_rehearsal_missed_wake_stalls_then_resumes() -> None:
    gh = fake()
    assert run(gh, 61)["labels"] == ["status:stalled", "turn:claude"]
    gh.store[4].append(msg(10, 0, 62))
    assert run(gh, 62)["labels"] == ["status:running", "turn:chatgpt"]


def test_rehearsal_post_failures_retry_and_lost_ack() -> None:
    gh = fake()
    body = msg(10, 0).body
    gh.fail_next_post = "error"
    with pytest.raises(ConnectionError):
        gh.post_comment(4, body)
    assert gh.posts == 0 and gh.comments(4) == []
    cid = gh.post_comment(4, body)
    assert gh.posts == 1 and gh.comments(4)[0].id == cid
    gh.clock = ts(5)
    second = msg(11, 1, 5)
    gh.fail_next_post = "lost_ack"
    with pytest.raises(PostLostAck):
        gh.post_comment(4, second.body)
    matches = [c for c in gh.comments(4) if PLAN.expected_msg_id(1) in c.body]
    assert len(matches) == 1 and gh.posts == 2
    saved = matches[0]
    assert saved.id == cid + 1 and saved.created_at == gh.clock
    assert (saved.author, saved.app_id) == (BOT, 15368)
    elapsed = (datetime.fromisoformat(gh.clock.replace("Z", "+00:00")) -
               datetime.fromisoformat(saved.created_at.replace("Z", "+00:00")))
    assert elapsed.total_seconds() / 60 == 0
    # A found msg_id ends the wake: no second post.
    assert gh.posts == 2 and gh.fail_next_post is None


def test_rehearsal_quota_exhausted_waits_for_human() -> None:
    """演练额度耗尽；真实处理是暂停等人工，不模拟或代发。"""
    gh = fake()
    result = run(gh, 61)
    assert result["labels"] == ["status:stalled", "turn:claude"]
    assert result["ledger"] == [] and not [c for c in gh.comments(4) if c.author != BOT]


def test_rehearsal_pause_resume_rejudges_by_id() -> None:
    gh = fake()
    run(gh, 1)
    gh.labels[4].add(STOP_LABEL)
    gh.store[4].extend([msg(11, 1, 2), msg(10, 0, 2)])
    paused = run(gh, 2)
    assert paused["labels"] == ["status:paused"] and paused["ledger"] == []
    gh.labels[4].remove(STOP_LABEL)
    resumed = run(gh, 3)
    assert resumed["ledger"] == [(10, ts(2)), (11, ts(2))]
    assert resumed["labels"] == ["status:running", "turn:claude"]


def test_rehearsal_cancel_preserves_ledger() -> None:
    gh = fake()
    gh.store[4] = [msg(10, 0)]
    run(gh, 1)
    _, board = find_board(gh.comments(4))
    before = gh.comments(4)
    labels = set(gh.labels[4])
    posts = gh.posts
    gh.infos[4] = IssueInfo(BODY, "owner", "closed", frozenset(), ts(0))
    assert "closed" in str(run(gh, 2)["skipped"])
    assert gh.comments(4) == before and gh.labels[4] == labels and gh.posts == posts
    verdict = arbitrate(PLAN, POLICY, before, board, ts(0), T0 + timedelta(minutes=2), False)
    assert verdict.board.ledger == board.ledger == [(10, ts(0))]


def test_rehearsal_recovery_after_comment_restored() -> None:
    gh = fake()
    gh.store[4] = [msg(10, 0)]
    run(gh, 1)
    accepted = next(c for c in gh.comments(4) if c.id == 10)
    gh.store[4] = [c for c in gh.store[4] if c.id != accepted.id]
    gh.store[4].append(msg(11, 1, 2))
    assert run(gh, 2).get("halted")
    assert run(gh, 3).get("halted")
    assert find_board(gh.comments(4))[1].ledger == [(10, ts(0))]
    gh.store[4].append(accepted)
    result = run(gh, 4)
    assert result["ledger"] == [(10, ts(0)), (11, ts(2))]
    assert result["labels"] == ["status:running", "turn:claude"]


def test_rehearsal_module_disclaimer() -> None:
    assert __doc__ is not None
    assert "REHEARSAL" in __doc__ and "Fake" in __doc__ and "不等于 G2 通过" in __doc__
