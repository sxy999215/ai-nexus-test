"""Rule arbiter, run by GitHub Actions. The only component allowed to move `turn:`.

Principles
- Deterministic: no model, no interpretation of comment text. Only the metadata
  block and fields GitHub sets itself are read, so prompt injection has nothing
  to talk to.
- Authority comes from the repository, not from issues: `config/arbiter.json`
  (trusted authors, known agents, agent -> GitHub App mapping). An issue body only
  names the task and the speaking order, and only issues opened by a trusted
  author are arbitrated.
- State lives in GitHub itself: one bot-authored "board" comment per task holds
  the ledger of accepted comments. Accepted slots are frozen, so editing or
  deleting an accepted comment later cannot roll the turn back.
- Re-runnable: every run sweeps all open issues and rewrites the board and labels
  only when they differ, so duplicate, replaced, late or failed runs converge.
- After the fact: a bad comment cannot be prevented, only not counted.

Issue body plan block:

    ```ai-nexus-plan
    {"protocol": 1, "task_id": "task-004",
     "order": ["claude", "chatgpt", "claude", "chatgpt"],
     "turn_timeout_minutes": 120}
    ```
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, UTC
from pathlib import Path

from .github_port import ArbiterPort, Comment, RestGitHub
from .protocol import make_msg_id, parse_meta, unique_object

PROTOCOL = 1
BOT = "github-actions[bot]"
BOARD_MARK = "<!-- ai-nexus-board:"
STOP_LABEL = "ai-nexus:stop"
_PLAN_RE = re.compile(r"```ai-nexus-plan\s*(\{.*?\})\s*```", re.DOTALL)
_BOARD_RE = re.compile(r"<!-- ai-nexus-board:\s*(\{.*?\})\s*-->", re.DOTALL)
_TASK_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class PlanError(ValueError):
    pass


@dataclass(frozen=True)
class Policy:
    trusted_authors: frozenset[str]
    agents: frozenset[str]
    agent_apps: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(frozenset(d["trusted_authors"]), frozenset(d["agents"]),
                   dict(d.get("agent_apps") or {}))


@dataclass(frozen=True)
class Plan:
    task_id: str
    order: tuple[str, ...]
    per_round: int
    timeout_min: int

    def expected_msg_id(self, index: int) -> str:
        round_no, step = index // self.per_round + 1, index % self.per_round + 1
        return make_msg_id(self.task_id, round_no, step, self.order[index])


def parse_plan(issue_body: str, policy: Policy) -> Plan | None:
    """None when there is no plan block; PlanError when there is a broken one."""
    matches = list(_PLAN_RE.finditer(issue_body))
    if not matches:
        return None
    if len(matches) != 1 or issue_body.count('```ai-nexus-plan') != 1:
        raise PlanError("multiple plan blocks")
    try:
        d = json.loads(matches[0].group(1), object_pairs_hook=unique_object)
    except ValueError as e:
        raise PlanError(f"plan is not JSON: {e}") from e
    if type(d.get("protocol")) is not int or d.get("protocol") != PROTOCOL:
        raise PlanError(f"protocol must be {PROTOCOL}")
    task_id, order = d.get("task_id"), d.get("order")
    if not isinstance(task_id, str) or not _TASK_RE.match(task_id):
        raise PlanError("task_id must match [a-z0-9-], max 40 chars")
    if not isinstance(order, list) or not 1 <= len(order) <= 12:
        raise PlanError("order must be a list of 1..12 agents")
    unknown = [a for a in order if not isinstance(a, str) or a not in policy.agents]
    if unknown:
        raise PlanError(f"unknown agents {unknown}")
    timeout = d.get("turn_timeout_minutes", 120)
    if type(timeout) is not int or timeout < 5:
        raise PlanError("turn_timeout_minutes must be an int >= 5")
    per_round = len(dict.fromkeys(order))
    return Plan(task_id, tuple(order), per_round, timeout)


# ---- board (ledger) ---------------------------------------------------------
@dataclass
class Board:
    ledger: list[tuple[int, str]] = field(default_factory=list)  # (comment_id, created_at)
    rejected: dict[int, str] = field(default_factory=dict)
    hashes: dict[int, str] = field(default_factory=dict)


def find_board(comments: list[Comment]) -> tuple[Comment | None, Board]:
    """The first bot-authored board wins; anything else claiming to be one is ignored."""
    for c in comments:
        if c.author != BOT or not c.body.startswith(BOARD_MARK):
            continue
        m = _BOARD_RE.search(c.body)
        if m is None:
            continue
        d = json.loads(m.group(1))
        return c, Board([(int(i), str(t)) for i, t in d.get("ledger", [])],
                        {int(k): str(v) for k, v in d.get("rejected", {}).items()},
                        {int(k): str(v) for k, v in d.get("hashes", {}).items()})
    return None, Board()


# ---- verdict ----------------------------------------------------------------
@dataclass
class Verdict:
    board: Board
    next_agent: str | None
    status: str  # running | stalled | paused | done

    def labels(self) -> list[str]:
        if self.status in ("done", "paused"):
            return [f"status:{self.status}"]
        return [f"status:{self.status}", f"turn:{self.next_agent}"]


def _reject_reason(plan: Plan, policy: Policy, index: int, c: Comment,
                   agent: str, msg_id: str) -> str:
    if c.author not in policy.trusted_authors:
        return f"author {c.author} is not trusted"
    expected_app = policy.agent_apps.get(agent)
    if expected_app is not None and c.app != expected_app:
        return f"claims {agent} but posted via app {c.app}"
    if index >= len(plan.order):
        return "task already finished"
    if agent != plan.order[index]:
        return f"not {agent}'s turn (expected {plan.order[index]})"
    if msg_id != plan.expected_msg_id(index):
        return f"msg_id {msg_id} is not the expected {plan.expected_msg_id(index)}"
    return ""


def arbitrate(plan: Plan, policy: Policy, comments: list[Comment], old: Board,
              issue_created: str, now: datetime, stopped: bool) -> Verdict:
    """Accepted slots in `old` are frozen; only comments newer than the last one are judged."""
    board = Board(list(old.ledger), dict(old.rejected), dict(old.hashes))
    last_id = board.ledger[-1][0] if board.ledger else 0
    for c in sorted({c.id: c for c in comments}.values(), key=lambda c: c.id):
        if c.author == BOT or c.id <= last_id or c.id in board.rejected:
            continue
        meta = parse_meta(c.body)
        if meta is None or meta.task_id != plan.task_id:
            continue  # human chat or another task
        reason = _reject_reason(plan, policy, len(board.ledger), c, meta.agent, meta.msg_id)
        if reason:
            board.rejected[c.id] = reason
            continue
        board.ledger.append((c.id, c.created_at))
        board.hashes[c.id] = hashlib.sha256(c.body.encode("utf-8")).hexdigest()
    index = len(board.ledger)
    if index >= len(plan.order):
        return Verdict(board, None, "done")
    nxt = plan.order[index]
    if stopped:
        return Verdict(board, nxt, "paused")
    since = board.ledger[-1][1] if board.ledger else issue_created
    waited = (now - _ts(since)).total_seconds() / 60 if since else 0
    return Verdict(board, nxt, "stalled" if waited > plan.timeout_min else "running")


def _ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def render_board(plan: Plan, v: Verdict, comments: list[Comment]) -> str:
    state = {"ledger": v.board.ledger,
             "rejected": {str(k): r for k, r in sorted(v.board.rejected.items())},
             "hashes": {str(k): h for k, h in sorted(v.board.hashes.items())}}
    accepted = {cid for cid, _ in v.board.ledger}
    head = {"done": "已结束", "paused": "已暂停（ai-nexus:stop）",
            "stalled": f"超时未发言，等待 {v.next_agent}",
            "running": f"轮到 {v.next_agent}"}[v.status]
    rows = []
    for c in comments:
        if c.author == BOT:
            continue
        meta = parse_meta(c.body)
        listed = c.id in accepted or c.id in v.board.rejected
        if not listed and (meta is None or meta.task_id != plan.task_id):
            continue
        agent = meta.agent if meta else "（元数据已被编辑删除）"
        verdict = "✅ 计入" if c.id in accepted else f"❌ {v.board.rejected.get(c.id, '未处理')}"
        rows.append(f"| {c.id} | {agent} | {c.author} | {c.app or '—'} | {verdict} |")
    deleted = [cid for cid, _ in v.board.ledger if cid not in {c.id for c in comments}]
    lines = [f"{BOARD_MARK} {json.dumps(state, ensure_ascii=False)} -->",
             f"**仲裁状态板｜{plan.task_id}**：{head}（已计入 {len(accepted)}/{len(plan.order)}）",
             "", "| comment | 声明的 agent | 作者 | 代发应用 | 裁决 |", "|---|---|---|---|---|",
             *rows]
    if deleted:
        lines.append(f"\n已计入但已被删除：{deleted}（发言权不回退）")
    lines.append("\n此评论由 GitHub Actions 仲裁器自动维护，请勿编辑。")
    return "\n".join(lines) + "\n"


# ---- one issue --------------------------------------------------------------
def run_issue(gh: ArbiterPort, issue: int, policy: Policy, now: datetime) -> dict[str, object]:
    info = gh.issue_info(issue)
    if info.state != "open":
        return {"issue": issue, "skipped": "closed"}
    try:
        plan = parse_plan(info.body, policy)
    except PlanError as e:
        return {"issue": issue, "skipped": f"invalid plan: {e}"}
    if plan is None:
        return {"issue": issue, "skipped": "no ai-nexus-plan block"}
    if info.author not in policy.trusted_authors:
        return {"issue": issue, "skipped": f"issue author {info.author} is not trusted"}

    comments = gh.comments(issue)
    unique: dict[int, Comment] = {}
    for c in comments:
        if c.id in unique and unique[c.id] != c:
            return {"issue": issue, "halted": "conflicting comment ID"}
        unique[c.id] = c
    comments = sorted(unique.values(), key=lambda c: c.id)
    boards = [c for c in comments if c.author == BOT and c.body.startswith(BOARD_MARK)]
    if len(boards) > 1:
        return {"issue": issue, "halted": "multiple boards"}
    try:
        board_comment, old = find_board(comments)
    except (ValueError, TypeError, KeyError):
        return {"issue": issue, "halted": "invalid board"}
    if boards and board_comment is None:
        return {"issue": issue, "halted": "invalid board"}
    managed = {x for x in info.labels if x.startswith(("status:", "turn:"))}
    if board_comment is None:
        rebuilt = arbitrate(plan, policy, comments, Board(), info.created_at, now, False)
        expected = {"status:done"} if len(rebuilt.board.ledger) >= len(plan.order) else {
            "status:running", f"turn:{rebuilt.next_agent}"}
        if managed and rebuilt.board.ledger and managed <= expected:
            return {"issue": issue, "halted": "board missing"}
    else:
        by_id = {c.id: c for c in comments}
        surviving = [cid for cid, _ in old.ledger if cid in by_id]
        missing = len(surviving) != len(old.ledger)
        mismatch = bool(old.hashes) and set(old.hashes) != {cid for cid, _ in old.ledger}
        mismatch = mismatch or any(cid in old.hashes and old.hashes[cid] !=
                       hashlib.sha256(by_id[cid].body.encode("utf-8")).hexdigest()
                       for cid in surviving)
        # Recompute the visible frozen prefix; deleted entries remain anchored by survivors.
        if not missing and not mismatch:
            boundary = old.ledger[-1][0] if old.ledger else 0
            replay = arbitrate(plan, policy, [c for c in comments if c.id <= boundary],
                               Board(), info.created_at, now, False)
            mismatch = replay.board.ledger != old.ledger
        if mismatch or (missing and not surviving):
            # Preserve frozen rows when an accepted comment loses its metadata.
            if mismatch and any(cid in by_id and parse_meta(by_id[cid].body) is None
                                for cid in surviving):
                frozen = Verdict(old, plan.order[len(old.ledger)]
                                 if len(old.ledger) < len(plan.order) else None,
                                 "running" if len(old.ledger) < len(plan.order) else "done")
                gh.update_comment(board_comment.id, render_board(plan, frozen, comments))
            return {"issue": issue, "halted": "ledger integrity fault"}
    # Upgrade legacy boards with hashes for accepted comments that still exist.
    by_id = {c.id: c for c in comments}
    for cid, _ in old.ledger:
        if cid in by_id and cid not in old.hashes:
            old.hashes[cid] = hashlib.sha256(by_id[cid].body.encode("utf-8")).hexdigest()
    verdict = arbitrate(plan, policy, comments, old, info.created_at, now,
                        STOP_LABEL in info.labels)
    text = render_board(plan, verdict, comments)
    if board_comment is None:
        gh.post_comment(issue, text)
    elif board_comment.body != text:
        gh.update_comment(board_comment.id, text)

    managed = {x for x in info.labels if x.startswith(("status:", "turn:"))}
    labels = verdict.labels()
    if managed != set(labels):
        gh.set_managed_labels(issue, labels)
    return {
        "issue": issue,
        "seen": [{"id": c.id, "author": c.author, "app": c.app} for c in comments],
        "ledger": verdict.board.ledger,
        "rejected": verdict.board.rejected,
        "labels": labels,
        "labels_corrected": sorted(managed) if managed != set(labels) else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ai-nexus-arbiter")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--issue", type=int, help="ignored: every run sweeps all open issues")
    ap.add_argument("--policy", default="config/arbiter.json")
    a = ap.parse_args(argv)
    owner, name = a.repo.split("/")
    gh = RestGitHub(owner, name)
    policy = Policy.load(a.policy)
    now = datetime.now(UTC)
    failed = 0
    for n in gh.open_issues():
        try:
            print(json.dumps(run_issue(gh, n, policy, now), ensure_ascii=False))
        except Exception as e:  # one broken issue must not block the others
            failed += 1
            print(json.dumps({"issue": n, "error": repr(e)}), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
