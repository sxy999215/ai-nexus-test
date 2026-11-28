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
from .protocol import Meta, make_msg_id, parse_meta, unique_object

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
    agent_app_ids: dict[str, int] = field(default_factory=dict)
    board_app_id: int = 15368

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(frozenset(d["trusted_authors"]), frozenset(d["agents"]),
                   dict(d.get("agent_apps") or {}), dict(d.get("agent_app_ids") or {}),
                   d["board_app_id"])


@dataclass(frozen=True)
class Plan:
    task_id: str
    order: tuple[str, ...]
    per_round: int
    timeout_min: int

    def digest(self) -> str:
        data = {"protocol": PROTOCOL, "task_id": self.task_id, "order": self.order,
                "turn_timeout_minutes": self.timeout_min}
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                         ensure_ascii=False).encode("utf-8")).hexdigest()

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
    plan_hash: str | None = None
    plan_version: int | None = None
    plan_migrated: bool = False
    identities: dict[int, dict[str, object]] = field(default_factory=dict)
    identity_migrated: bool = False


def find_board(comments: list[Comment], board_app_id: int = 15368) -> tuple[Comment | None, Board]:
    """The first bot-authored board wins; anything else claiming to be one is ignored."""
    for c in comments:
        if c.author != BOT or c.app_id != board_app_id or not c.body.startswith(BOARD_MARK):
            continue
        m = _BOARD_RE.search(c.body)
        if m is None:
            continue
        d = json.loads(m.group(1), object_pairs_hook=unique_object)
        if not isinstance(d, dict):
            raise ValueError("invalid board")
        ledger = d.get("ledger", [])
        if not isinstance(ledger, list):
            raise ValueError("invalid ledger")
        for entry in ledger:
            if (not isinstance(entry, list) or len(entry) != 2 or type(entry[0]) is not int
                    or not isinstance(entry[1], str)):
                raise ValueError("invalid ledger entry")
            if _ts(entry[1]).utcoffset() is None:
                raise ValueError("timestamp lacks timezone")
        def mapping(name: str, data: dict[str, object] = d) -> dict[int, str]:
            value = data.get(name, {})
            if not isinstance(value, dict) or any(
                not isinstance(k, str) or not k.isdecimal() or not isinstance(v, str)
                for k, v in value.items()
            ):
                raise ValueError("invalid mapping")
            return {int(k): v for k, v in value.items()}
        ph, pv, pm = d.get("plan_hash"), d.get("plan_version"), d.get("plan_migrated", False)
        if ((ph is not None and not isinstance(ph, str)) or
                (pv is not None and type(pv) is not int) or type(pm) is not bool):
            raise ValueError("invalid plan state")
        identities = d.get("identities", {})
        im = d.get("identity_migrated", False)
        if not isinstance(identities, dict) or type(im) is not bool:
            raise ValueError("invalid identities")
        for key, value in identities.items():
            if (not isinstance(key, str) or not key.isdecimal() or not isinstance(value, dict)
                    or not isinstance(value.get("agent"), str)
                    or not isinstance(value.get("author"), str)
                    or (value.get("app") is not None and not isinstance(value.get("app"), str))
                    or (value.get("app_id") is not None and type(value.get("app_id")) is not int)):
                raise ValueError("invalid identity")
        return c, Board([(entry[0], entry[1]) for entry in ledger], mapping("rejected"),
                        mapping("hashes"), ph, pv, pm,
                        {int(k): v for k, v in identities.items()}, im)
    return None, Board()


# ---- verdict ----------------------------------------------------------------
@dataclass
class Verdict:
    board: Board
    next_agent: str | None
    status: str  # running | stalled | paused | done | halted
    halt_reason: str | None = None

    def labels(self) -> list[str]:
        if self.status in ("done", "paused", "halted"):
            return [f"status:{self.status}"]
        return [f"status:{self.status}", f"turn:{self.next_agent}"]


def _reject_reason(plan: Plan, policy: Policy, index: int, c: Comment,
                   meta: Meta, issue: int) -> str:
    if c.author not in policy.trusted_authors:
        return f"author {c.author} is not trusted"
    if meta.agent not in policy.agents:
        return "unknown agent"
    expected_app = policy.agent_app_ids.get(meta.agent)
    if type(expected_app) is not int or c.app_id != expected_app:
        return f"claims {meta.agent} but posted via app {c.app} (ID {c.app_id})"
    if index >= len(plan.order):
        return "task already finished"
    if meta.agent != plan.order[index]:
        return f"not {meta.agent}'s turn (expected {plan.order[index]})"
    if meta.msg_id != plan.expected_msg_id(index):
        return f"msg_id {meta.msg_id} is not the expected {plan.expected_msg_id(index)}"
    previous = plan.expected_msg_id(index - 1) if index else None
    nxt = plan.order[index + 1] if index + 1 < len(plan.order) else None
    checks = {"task_id": (meta.task_id, plan.task_id), "issue_id": (meta.issue_id, issue),
              "round": (meta.round, index // plan.per_round + 1),
              "step": (meta.step, index % plan.per_round + 1),
              "reply_to": (meta.reply_to, previous), "next": (meta.next, nxt),
              "lease_id": (meta.lease_id, "manual"), "version": (meta.version, PROTOCOL)}
    for name, (actual, expected) in checks.items():
        if actual != expected or (name in ("issue_id", "round", "step", "version")
                                  and type(actual) is not int):
            return f"invalid {name}"
    return ""


def arbitrate(plan: Plan, policy: Policy, comments: list[Comment], old: Board,
              issue_created: str, now: datetime, stopped: bool, issue: int = 4) -> Verdict:
    """Accepted slots in `old` are frozen; only comments newer than the last one are judged."""
    board = Board(list(old.ledger), dict(old.rejected), dict(old.hashes),
                  old.plan_hash, old.plan_version, old.plan_migrated,
                  dict(old.identities), old.identity_migrated)
    if stopped:
        nxt = plan.order[len(board.ledger)] if len(board.ledger) < len(plan.order) else None
        return Verdict(board, nxt, "paused" if nxt is not None else "done")
    last_id = board.ledger[-1][0] if board.ledger else 0
    for c in sorted({c.id: c for c in comments}.values(), key=lambda c: c.id):
        if c.author == BOT or c.id <= last_id or c.id in board.rejected:
            continue
        meta = parse_meta(c.body)
        if meta is None:
            continue
        reason = _reject_reason(plan, policy, len(board.ledger), c, meta, issue)
        if reason:
            board.rejected[c.id] = reason
            continue
        board.ledger.append((c.id, c.created_at))
        board.hashes[c.id] = hashlib.sha256(c.body.encode("utf-8")).hexdigest()
        board.identities[c.id] = {"agent": meta.agent, "author": c.author,
                                  "app": c.app, "app_id": c.app_id}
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


def _md(value: str) -> str:
    return (value.replace("\\", "\\\\").replace("|", "\\|").replace("`", "\\`")
            .replace("\r", " ").replace("\n", " "))


def render_board(plan: Plan, v: Verdict, comments: list[Comment]) -> str:
    state = {"ledger": v.board.ledger,
             "rejected": {str(k): r for k, r in sorted(v.board.rejected.items())},
             "hashes": {str(k): h for k, h in sorted(v.board.hashes.items())},
             "plan_hash": v.board.plan_hash, "plan_version": v.board.plan_version,
             "plan_migrated": v.board.plan_migrated,
             "identities": {str(k): val for k, val in sorted(v.board.identities.items())},
             "identity_migrated": v.board.identity_migrated}
    accepted = {cid for cid, _ in v.board.ledger}
    head = {"done": "已结束", "paused": "已暂停（ai-nexus:stop）",
            "halted": f"已停机（{_md(v.halt_reason or 'unknown')}）",
            "stalled": f"超时未发言，等待 {v.next_agent}",
            "running": f"轮到 {v.next_agent}"}[v.status]
    rows = []
    visible_rejected = set(sorted(v.board.rejected)[-20:])
    for c in comments:
        if c.author == BOT:
            continue
        meta = parse_meta(c.body)
        if c.id in v.board.rejected and c.id not in visible_rejected:
            continue
        listed = c.id in accepted or c.id in v.board.rejected
        if not listed and (v.status == "paused" or meta is None or meta.task_id != plan.task_id):
            continue
        agent = meta.agent if meta else "（元数据已被编辑删除）"
        verdict = "✅ 计入" if c.id in accepted else f"❌ {v.board.rejected.get(c.id, '未处理')}"
        rows.append(f"| {c.id} | {_md(agent)} | {_md(c.author)} | "
                    f"{_md(c.app or '—')} | {_md(verdict)} |")
    present = {c.id: c for c in comments}
    for cid, _ in v.board.ledger:
        identity = v.board.identities.get(cid, {})
        original_hash = v.board.hashes.get(cid, '')
        current = present.get(cid)
        if current is None:
            status = "已删除"
        elif parse_meta(current.body) is None:
            status = "元数据已被编辑删除"
        else:
            digest = hashlib.sha256(current.body.encode("utf-8")).hexdigest()
            status = ("未改动" if digest == original_hash
                      else f"已编辑（当前 SHA-256 前缀 {digest[:12]}）")
        app_info = f"{_md(str(identity.get('app') or '—'))} (ID {_md(str(identity.get('app_id')))})"
        rows.append(f"| {cid} | {_md(str(identity.get('agent', '未知')))} | "
                    f"{_md(str(identity.get('author', '未知')))} | "
                    f"{app_info} | "
                    f"原 SHA-256 {original_hash[:12]}；{status} |")
    for cid in sorted(visible_rejected):
        if cid not in present:
            rows.append(f"| {cid} | — | — | — | ❌ {_md(v.board.rejected[cid])} |")
    deleted = [cid for cid, _ in v.board.ledger if cid not in {c.id for c in comments}]
    lines = [f"{BOARD_MARK} {json.dumps(state, ensure_ascii=False)} -->",
             f"**仲裁状态板｜{plan.task_id}**：{head}（已计入 {len(accepted)}/{len(plan.order)}）",
             "", "| comment | 声明的 agent | 作者 | 代发应用 | 裁决 |", "|---|---|---|---|---|",
             *rows]
    omitted = max(0, len(v.board.rejected) - 20)
    lines.append(f"\n拒绝记录共 {len(v.board.rejected)} 条，省略 {omitted} 条。")
    if v.board.identity_migrated:
        lines.append("\n旧板身份按现存评论补录；不能证明此前未改，须人工核对。")
    if v.board.plan_migrated:
        lines.append("\n旧板迁移时按当前计划补录摘要；不能证明此前未改，须人工核对。")
    if deleted:
        lines.append(f"\n已计入但已被删除：{deleted}（发言权不回退）")
    lines.append("\n此评论由 GitHub Actions 仲裁器自动维护，请勿编辑。")
    return "\n".join(lines) + "\n"


# ---- one issue --------------------------------------------------------------
def run_issue(gh: ArbiterPort, issue: int, policy: Policy, now: datetime) -> dict[str, object]:
    info = gh.issue_info(issue)
    def halt(reason: str, comments: list[Comment]) -> dict[str, object]:
        # Labels are the participants' authority; attempt them even if the board is broken.
        errors: list[str] = []
        try:
            gh.set_managed_labels(issue, Verdict(Board(), None, "halted", reason).labels())
        except Exception:
            errors.append("labels")
        for c in comments:
            if (c.author != BOT or c.app_id != policy.board_app_id
                    or not c.body.startswith(BOARD_MARK)):
                continue
            lines = c.body.splitlines()
            headline = f"**仲裁状态板**：已停机（{_md(reason)}）"
            if len(lines) > 1 and lines[1].startswith("**仲裁状态板"):
                lines[1] = headline
            else:
                lines.insert(1, headline)
            try:
                gh.update_comment(c.id, "\n".join(lines) + "\n")
            except Exception:
                errors.append("board")
        result: dict[str, object] = {"issue": issue, "halted": reason}
        if errors:
            result["halt_write_failed"] = errors
        return result

    if info.state != "open":
        return {"issue": issue, "skipped": "closed"}
    try:
        plan = parse_plan(info.body, policy)
    except PlanError as e:
        comments = gh.comments(issue)
        if any(c.author == BOT and c.app_id == policy.board_app_id and
               c.body.startswith(BOARD_MARK) for c in comments):
            return halt("invalid plan", comments)
        return {"issue": issue, "skipped": f"invalid plan: {e}"}
    if plan is None:
        comments = gh.comments(issue)
        if any(c.author == BOT and c.app_id == policy.board_app_id and
               c.body.startswith(BOARD_MARK) for c in comments):
            return halt("plan block missing", comments)
        return {"issue": issue, "skipped": "no ai-nexus-plan block"}
    if info.author not in policy.trusted_authors:
        return {"issue": issue, "skipped": f"issue author {info.author} is not trusted"}

    comments = gh.comments(issue)
    unique: dict[int, Comment] = {}
    for c in comments:
        if c.id in unique and unique[c.id] != c:
            return halt("conflicting comment ID", comments)
        unique[c.id] = c
    comments = sorted(unique.values(), key=lambda c: c.id)
    boards = [c for c in comments if c.author == BOT and c.body.startswith(BOARD_MARK)]
    if len(boards) > 1:
        return halt("multiple boards", comments)
    try:
        board_comment, old = find_board(comments, policy.board_app_id)
    except (ValueError, TypeError, KeyError):
        return halt("invalid board", comments)
    if boards and board_comment is None:
        return halt("invalid board", comments)
    if (board_comment is not None and (old.plan_hash is not None or old.plan_version is not None)
            and (old.plan_hash != plan.digest() or type(old.plan_version) is not int
                 or old.plan_version != PROTOCOL)):
        return halt("plan mismatch", comments)
    migrated = board_comment is not None and old.plan_hash is None and old.plan_version is None
    old.plan_hash, old.plan_version = plan.digest(), PROTOCOL
    old.plan_migrated = old.plan_migrated or migrated
    managed = {x for x in info.labels if x.startswith(("status:", "turn:"))}
    if board_comment is None:
        if managed:
            return halt("board missing", comments)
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
                               Board(rejected=dict(old.rejected)), info.created_at, now,
                               False, issue)
            mismatch = replay.board.ledger != old.ledger
        if mismatch or (missing and not surviving):
            # Preserve frozen rows when an accepted comment loses its metadata.
            if mismatch:
                frozen = Verdict(old, None, "halted", "ledger integrity fault")
                try:
                    gh.update_comment(board_comment.id, render_board(plan, frozen, comments))
                except Exception:
                    return halt("board update failed", comments)
            return halt("ledger integrity fault", gh.comments(issue))
    # Upgrade legacy boards with hashes for accepted comments that still exist.
    by_id = {c.id: c for c in comments}
    for cid, _ in old.ledger:
        if cid in by_id and cid not in old.hashes:
            old.hashes[cid] = hashlib.sha256(by_id[cid].body.encode("utf-8")).hexdigest()
    for cid, _ in old.ledger:
        if cid in by_id and cid not in old.identities:
            c = by_id[cid]
            meta = parse_meta(c.body)
            old.identities[cid] = {"agent": meta.agent if meta else "未知", "author": c.author,
                                   "app": c.app, "app_id": c.app_id}
            old.identity_migrated = True
    verdict = arbitrate(plan, policy, comments, old, info.created_at, now,
                        STOP_LABEL in info.labels, issue)
    text = render_board(plan, verdict, comments)
    managed = {x for x in info.labels if x.startswith(("status:", "turn:"))}
    labels = verdict.labels()
    try:
        if board_comment is None:
            gh.post_comment(issue, text)
        elif board_comment.body != text:
            gh.update_comment(board_comment.id, text)
        if managed != set(labels):
            gh.set_managed_labels(issue, labels)
    except Exception:
        # Transient write failure: report it but write nothing. A persistent
        # status:halted label here would trip the board-missing rule on the
        # next run (board still missing + managed label present) and the
        # retry could never happen; the next run retries the write instead.
        return {"issue": issue, "halted": "write failed"}
    return {
        "issue": issue,
        "migration": ("current plan recorded; prior changes cannot be proven absent; "
                      "manual review required") if migrated else None,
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
