from copy import deepcopy
from hashlib import sha256

from ai_nexus.arbiter import Board, Plan
from ai_nexus.github_port import Comment
from ai_nexus.host_summary import build_host_summary
from ai_nexus.protocol import Meta, render_comment, strip_meta


def plan() -> Plan:
    return Plan("task-001", ("claude", "chatgpt", "muse"), 3, 120)


def comment(cid: int, agent: str, text: str) -> Comment:
    meta = Meta(agent, f"msg-{cid}", "task-001", 1, 1, cid, None, None, "manual", "manual")
    return Comment(cid, render_comment(meta, "发言", text), "author", "app", "time", 1)


def sample() -> tuple[Board, list[Comment]]:
    comments = [comment(1, "claude", "支持方案"), comment(2, "chatgpt", "反对方案")]
    return Board(ledger=[(1, "t1"), (2, "t2")], hashes={1: "a" * 64, 2: "b" * 64},
                 identities={1: {"agent": "claude"}, 2: {"agent": "chatgpt"}}), comments


def test_five_sections_present() -> None:
    board, comments = sample()
    result = build_host_summary(plan(), board, comments)
    assert set(result) == {"task_id", "facts", "speculations", "disagreements", "evidence",
                           "unresolved"}
    assert result["task_id"] == "task-001"


def test_facts_have_sources() -> None:
    board, comments = sample()
    board.rejected[3] = "拒绝"
    facts = build_host_summary(plan(), board, comments)["facts"]
    assert [f["statement"] for f in facts] == ["已计入 2/3 条发言", "评论 1 已计入（claude）",
                                                 "评论 2 已计入（chatgpt）", "被拒 1 条"]
    assert [f["sources"] for f in facts] == [[1, 2], [1], [2], [3]]
    assert all(f["sources"] and all(type(cid) is int for cid in f["sources"]) for f in facts)


def test_speculations_empty() -> None:
    result = build_host_summary(plan(), Board(), [])
    assert result["speculations"]["items"] == []
    assert "须主持人填写" in result["speculations"]["note"]


def test_disagreements_side_by_side() -> None:
    board, comments = sample()
    items = build_host_summary(plan(), board, comments)["disagreements"]["items"]
    assert [item["agent"] for item in items] == ["claude", "chatgpt"]
    assert items[0]["excerpts"] == [strip_meta(comments[0].body)[:200]]
    assert items[1]["excerpts"] == [strip_meta(comments[1].body)[:200]]
    assert "支持方案" in items[0]["excerpts"][0]
    assert "反对方案" in items[1]["excerpts"][0]


def test_majority_not_fact() -> None:
    comments = [comment(1, "claude", "赞成"), comment(2, "chatgpt", "赞成"),
                comment(3, "muse", "反对")]
    result = build_host_summary(plan(), Board(ledger=[(1, "a"), (2, "b"), (3, "c")]), comments)
    assert all("赞成" not in f["statement"] and "反对" not in f["statement"]
               for f in result["facts"])
    assert [item["agent"] for item in result["disagreements"]["items"]] == [
        "claude", "chatgpt", "muse"]


def test_rejected_and_halted_unresolved() -> None:
    board, comments = sample()
    board.rejected[4] = "身份不符"
    comments.append(comment(4, "muse", "内容"))
    result = build_host_summary(plan(), board, comments, "ledger integrity fault")
    assert {"kind": "rejected", "detail": "身份不符", "comment_id": 4,
            "agent": "muse"} in result["unresolved"]
    assert {"kind": "halted", "detail": "ledger integrity fault", "comment_id": None,
            "agent": None} in result["unresolved"]
    assert result["evidence"]["rejected"] == [{"comment_id": 4, "reason": "身份不符"}]


def test_empty_board() -> None:
    result = build_host_summary(plan(), Board(), [])
    assert result["facts"] == []
    assert result["speculations"]["items"] == []
    assert result["disagreements"]["items"] == []
    assert result["evidence"]["accepted"] == []
    assert result["evidence"]["rejected"] == []
    assert any(item["kind"] == "needs_human_decision" for item in result["unresolved"])


def test_all_rejected() -> None:
    result = build_host_summary(plan(), Board(rejected={9: "b", 4: "a"}), [])
    assert result["facts"] == [{"statement": "被拒 2 条", "sources": [4, 9]}]
    assert [x["comment_id"] for x in result["unresolved"] if x["kind"] == "rejected"] == [4, 9]
    assert [x["agent"] for x in result["unresolved"] if x["kind"] == "missing_speaker"] == [
        "claude", "chatgpt", "muse"]


def test_missing_speaker() -> None:
    board, comments = sample()
    missing = [x["agent"] for x in build_host_summary(plan(), board, comments)["unresolved"]
               if x["kind"] == "missing_speaker"]
    assert missing == ["muse"]


def test_deleted_accepted_comment() -> None:
    board = Board(ledger=[(7, "t")], identities={7: {"agent": "claude"}})
    result = build_host_summary(plan(), board, [])
    assert result["disagreements"]["items"] == [{"agent": "claude", "comment_ids": [7],
                                                 "excerpts": []}]
    assert {"kind": "missing_comment", "detail": "评论 7 已计入但已被删除",
            "comment_id": 7, "agent": "claude"} in result["unresolved"]
    assert result["evidence"]["accepted"][0]["sha256_prefix"] == ""


def test_inputs_not_mutated() -> None:
    board, comments = sample()
    original = deepcopy((plan(), board, comments))
    p = plan()
    build_host_summary(p, board, comments)
    assert (p, board, comments) == original


def test_evidence_sha_prefix() -> None:
    board, comments = sample()
    del board.hashes[2]
    result = build_host_summary(plan(), board, comments)
    accepted = result["evidence"]["accepted"]
    assert accepted == [
        {"comment_id": 1, "agent": "claude", "sha256_prefix": "a" * 12, "created_at": "t1"},
        {"comment_id": 2, "agent": "chatgpt",
         "sha256_prefix": sha256(comments[1].body.encode("utf-8")).hexdigest()[:12],
         "created_at": "t2"},
    ]
    assert result["evidence"]["plan_digest_prefix"] == plan().digest()[:12]
