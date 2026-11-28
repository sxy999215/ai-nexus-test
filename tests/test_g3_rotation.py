"""全部是 FakeGitHub 演练，证明仲裁逻辑，不是真实 GitHub 验证。"""

from datetime import UTC, datetime, timedelta

from ai_nexus.arbiter import BOT, Board, Policy, Verdict, arbitrate, parse_plan, run_issue
from ai_nexus.github_port import Comment, FakeGitHub, IssueInfo
from ai_nexus.protocol import Meta, render_comment

T0 = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)
APPS = {"claude": "claude-github-mcp-connector", "chatgpt": "chatgpt-codex-connector",
        "muse": "muse-test-app"}
IDS = {"claude": 2853652, "chatgpt": 1144995, "muse": 999999}
POLICY = Policy(frozenset({"owner"}), frozenset(APPS), APPS, IDS, 15368)
BODY = '''```ai-nexus-plan
{"protocol": 1, "task_id": "g3-rot",
 "order": ["claude", "chatgpt", "muse", "claude", "chatgpt", "muse"],
 "turn_timeout_minutes": 60}
```'''
PLAN = parse_plan(BODY, POLICY)
assert PLAN is not None


def ts(minute) -> str:  # type: ignore[no-untyped-def]
    return (T0 + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z")


def msg(index) -> Comment:  # type: ignore[no-untyped-def]
    assert PLAN is not None
    agent = PLAN.order[index]
    meta = Meta(agent, PLAN.expected_msg_id(index), "g3-rot", 4, index // 3 + 1,
                index % 3 + 1, PLAN.expected_msg_id(index - 1) if index else None,
                PLAN.order[index + 1] if index + 1 < len(PLAN.order) else None,
                "github", "manual")
    return Comment(index + 1, render_comment(meta, "演练", "正文"), "owner", APPS[agent],
                   ts(index), IDS[agent])


def judge(comments, minute) -> Verdict:  # type: ignore[no-untyped-def]
    assert PLAN is not None
    return arbitrate(PLAN, POLICY, comments, Board(), ts(0), T0 + timedelta(minutes=minute), False)


def test_two_rounds_and_fake_issue():  # type: ignore[no-untyped-def]
    assert PLAN is not None
    comments = []
    for i in range(6):
        comments.append(msg(i))
        verdict = judge(comments, 10)
        assert [cid for cid, _ in verdict.board.ledger] == list(range(1, i + 2))
        assert verdict.next_agent == (PLAN.order[i + 1] if i < 5 else None)
    assert verdict.status == "done"
    gh = FakeGitHub(bodies={4: BODY}, store={4: comments}, poster=BOT,
                    infos={4: IssueInfo(BODY, "owner", "open", frozenset(), ts(0))})
    gh.clock = ts(10)
    result = run_issue(gh, 4, POLICY, T0 + timedelta(minutes=10))
    assert result["labels"] == ["status:done"]
    assert gh.labels[4] == {"status:done"}
    assert len([c for c in gh.comments(4) if c.author == BOT]) == 1


def test_timeout_and_recovery():  # type: ignore[no-untyped-def]
    comments = [msg(0), msg(1)]
    verdict = judge(comments, 10)
    assert verdict.status == "running" and verdict.next_agent == "muse"
    verdict = judge(comments, 62)
    assert verdict.status == "stalled" and verdict.next_agent == "muse"
    assert len(verdict.board.ledger) == 2
    refusal = Comment(9, "我拒绝回答", "owner", None, ts(62))
    verdict = judge([*comments, refusal], 62)
    assert len(verdict.board.ledger) == 2 and verdict.next_agent == "muse"
    from dataclasses import replace

    recovered = replace(msg(2), created_at=ts(63))
    verdict = judge([*comments, refusal, recovered], 64)
    assert verdict.status == "running" and len(verdict.board.ledger) == 3
    assert verdict.next_agent == "claude"


def test_forged_identity():  # type: ignore[no-untyped-def]
    from dataclasses import replace

    forged = replace(msg(2), app=APPS["claude"], app_id=IDS["claude"])
    verdict = judge([msg(0), msg(1), forged], 10)
    assert "claims muse" in verdict.board.rejected[forged.id]
    assert len(verdict.board.ledger) == 2 and verdict.next_agent == "muse"
