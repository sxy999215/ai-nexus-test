"""Build a sourced host summary draft from an existing arbitration board."""

from hashlib import sha256
from typing import TypedDict

from .arbiter import Board, Plan
from .github_port import Comment
from .protocol import parse_meta, strip_meta


class Fact(TypedDict):
    statement: str
    sources: list[int]


class Group(TypedDict):
    agent: str
    comment_ids: list[int]
    excerpts: list[str]


class Speculations(TypedDict):
    items: list[str]
    note: str


class Disagreements(TypedDict):
    items: list[Group]
    note: str


class Accepted(TypedDict):
    comment_id: int
    agent: str
    sha256_prefix: str
    created_at: str


class Rejected(TypedDict):
    comment_id: int
    reason: str


class Evidence(TypedDict):
    plan_digest_prefix: str
    accepted: list[Accepted]
    rejected: list[Rejected]


class Unresolved(TypedDict):
    kind: str
    detail: str
    comment_id: int | None
    agent: str | None


class HostSummary(TypedDict):
    task_id: str
    facts: list[Fact]
    speculations: Speculations
    disagreements: Disagreements
    evidence: Evidence
    unresolved: list[Unresolved]


def build_host_summary(
    plan: Plan, board: Board, comments: list[Comment], halted: str | None = None
) -> HostSummary:
    """Return a draft without interpreting opinions or changing the inputs."""
    by_id = {comment.id: comment for comment in comments}

    def agent_for(cid: int) -> str | None:
        identity = board.identities.get(cid, {}).get("agent")
        if isinstance(identity, str) and identity:
            return identity
        comment = by_id.get(cid)
        meta = parse_meta(comment.body) if comment is not None else None
        return meta.agent if meta and isinstance(meta.agent, str) and meta.agent else None

    facts: list[Fact] = []
    groups: dict[str, Group] = {}
    accepted: list[Accepted] = []
    unresolved: list[Unresolved] = []
    if board.ledger:
        facts.append({"statement": f"已计入 {len(board.ledger)}/{len(plan.order)} 条发言",
                      "sources": [cid for cid, _ in board.ledger]})
    for cid, created_at in board.ledger:
        agent = agent_for(cid) or "未知"
        facts.append({"statement": f"评论 {cid} 已计入（{agent}）", "sources": [cid]})
        group = groups.setdefault(agent, {"agent": agent, "comment_ids": [], "excerpts": []})
        group["comment_ids"].append(cid)
        comment = by_id.get(cid)
        digest = board.hashes.get(cid)
        if digest is None:
            digest = sha256(comment.body.encode("utf-8")).hexdigest() if comment else ""
        accepted.append({"comment_id": cid, "agent": agent, "sha256_prefix": digest[:12],
                         "created_at": created_at})
        if comment is None:
            unresolved.append({"kind": "missing_comment", "detail": f"评论 {cid} 已计入但已被删除",
                               "comment_id": cid, "agent": agent_for(cid)})
    for group in groups.values():
        group["comment_ids"].sort()
        group["excerpts"] = [strip_meta(by_id[cid].body)[:200] for cid in group["comment_ids"]
                             if cid in by_id]
    rejected: list[Rejected] = []
    if board.rejected:
        facts.append({"statement": f"被拒 {len(board.rejected)} 条",
                      "sources": sorted(board.rejected)})
    for cid, reason in sorted(board.rejected.items()):
        rejected.append({"comment_id": cid, "reason": reason})
        unresolved.append({"kind": "rejected", "detail": reason, "comment_id": cid,
                           "agent": agent_for(cid)})
    if halted is not None:
        unresolved.append({"kind": "halted", "detail": halted, "comment_id": None,
                           "agent": None})
    for agent in dict.fromkeys(plan.order):
        if agent not in groups:
            unresolved.append({"kind": "missing_speaker", "detail": f"{agent} 未发言",
                               "comment_id": None, "agent": agent})
    if not board.ledger and not board.rejected and halted is None:
        unresolved.append({"kind": "needs_human_decision",
                           "detail": "台账为空，尚无已计入或被拒发言，待人工决定下一步",
                           "comment_id": None, "agent": None})
    return {
        "task_id": plan.task_id,
        "facts": facts,
        "speculations": {"items": [], "note": "须主持人填写；本函数不产生推测内容，不得编造"},
        "disagreements": {"items": list(groups.values()),
                          "note": ("各方观点并列，不调和、不掩盖；多数同意的观点仍为观点，"
                                   "未升格为事实")},
        "evidence": {"plan_digest_prefix": plan.digest()[:12], "accepted": accepted,
                     "rejected": rejected},
        "unresolved": unresolved,
    }
