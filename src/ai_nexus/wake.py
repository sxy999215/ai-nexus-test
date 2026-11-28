"""G2 preparation only: never activated or used on production; generator is caller-supplied."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from .arbiter import BOARD_MARK, BOT, STOP_LABEL, Plan, PlanError, Policy, find_board, parse_plan
from .github_port import ArbiterPort, Comment
from .protocol import parse_meta, strip_meta


class WakeRunner:
    """Perform one bounded wake attempt through the supplied port."""

    def __init__(self, port: ArbiterPort, policy: Policy, issue: int,
                 generator: Callable[[list[str], Plan], str | None], now: datetime) -> None:
        self.port = port
        self.policy = policy
        self.issue = issue
        self.generator = generator
        self.now = now

    def run_once(self) -> dict[str, object]:
        agent: str | None = None
        round_no: int | None = None
        step: int | None = None
        msg_id: str | None = None

        def result(reason: str, comment_id: int | None = None) -> dict[str, object]:
            posted = comment_id is not None
            return {"stopped": not posted, "reason": reason, "posted": posted,
                    "comment_id": comment_id, "msg_id": msg_id, "agent": agent,
                    "round": round_no, "step": step, "now": self.now.isoformat()}

        info = self.port.issue_info(self.issue)
        comments = self.port.comments(self.issue)
        if info.state != "open":
            return result("closed-issue")
        try:
            plan = parse_plan(info.body, self.policy)
        except PlanError:
            return result("invalid-plan")
        if plan is None:
            return result("no-plan")
        if info.author not in self.policy.trusted_authors:
            return result("untrusted-author")
        boards = [c for c in comments if c.author == BOT and c.body.startswith(BOARD_MARK)]
        if len(boards) > 1:
            return result("multiple-boards")
        try:
            board_comment, board = find_board(comments, self.policy.board_app_id)
        except (ValueError, TypeError, KeyError):
            return result("invalid-board")
        if boards and board_comment is None:
            return result("invalid-board")
        turns = [label for label in info.labels if label.startswith("turn:")]
        if not turns:
            return result("turn-missing")
        if len(turns) != 1:
            return result("turn-ambiguous")
        agent = turns[0][len("turn:"):]
        if agent not in self.policy.agents:
            return result("turn-unknown-agent")
        index = len(board.ledger)
        if index >= len(plan.order):
            return result("already-done")
        if agent != plan.order[index]:
            return result("turn-mismatch")
        statuses = {label for label in info.labels if label.startswith("status:")}
        if STOP_LABEL in info.labels:
            return result("paused")
        if statuses == {"status:paused"}:
            return result("paused")
        if statuses == {"status:stalled"}:
            return result("stalled")
        if statuses == {"status:done"}:
            return result("already-done")
        if statuses != {"status:running"}:
            return result("not-running")
        round_no, step = index // plan.per_round + 1, index % plan.per_round + 1
        if round_no == 1:
            context = [info.body]
        else:
            ids = {cid for cid, _ in board.ledger}
            context = []
            for comment in sorted(comments, key=lambda c: c.id):
                if comment.id not in ids or comment == board_comment:
                    continue
                meta = parse_meta(comment.body)
                if meta is not None and meta.round == 1:
                    context.append(strip_meta(comment.body))
        body = self.generator(context, plan)
        if body is None:
            return result("generator-abstained")
        if not isinstance(body, str) or not body.strip():
            return result("generator-invalid")
        meta = parse_meta(body)
        if meta is None:
            return result("bad-meta")
        msg_id = plan.expected_msg_id(index)
        if meta.msg_id != msg_id:
            return result("msg-id-mismatch")
        if (meta.task_id != plan.task_id or meta.issue_id != self.issue or meta.round != round_no
                or meta.step != step or meta.agent != agent):
            return result("meta-mismatch")

        def find_posted(comments: list[Comment]) -> int | None:
            for comment in comments:
                found = parse_meta(comment.body)
                if found is not None and found.msg_id == msg_id:
                    return comment.id
            return None

        if find_posted(self.port.comments(self.issue)) is not None:
            return result("already-posted")
        info2 = self.port.issue_info(self.issue)
        turns2 = {label for label in info2.labels if label.startswith("turn:")}
        statuses2 = {label for label in info2.labels if label.startswith("status:")}
        if turns2 != {f"turn:{agent}"} or statuses2 != {"status:running"} or (
            STOP_LABEL in info2.labels
        ):
            return result("token-changed")
        for _ in range(2):
            try:
                return result("posted", self.port.post_comment(self.issue, body))
            except Exception:
                comment_id = find_posted(self.port.comments(self.issue))
                if comment_id is not None:
                    return result("posted", comment_id)
        return result("post-failed")
