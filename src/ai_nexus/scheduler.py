"""Timed GitHub Issue polling with bounded, claimed wake attempts."""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol, cast

from .arbiter import STOP_LABEL, Plan, PlanError, Policy, find_board, parse_plan
from .github_port import ArbiterPort
from .protocol import Meta, parse_meta, render_comment, strip_meta
from .wake import WakeRunner


class ChatAdapter(Protocol):
    def identity(self) -> str: ...
    def is_available(self) -> bool: ...
    def generate(self, context: list[str], task: str, timeout_s: int) -> str | None: ...


class DiscussionStore(Protocol):
    def save_discussion(self, state: dict[str, object]) -> None: ...
    def load_discussion(self, disc_id: str) -> dict[str, object] | None: ...
    def record_posted(self, msg_id: str, comment_id: int) -> None: ...
    def is_posted(self, msg_id: str) -> bool: ...
    def list_active(self) -> list[object]: ...
    def claim(self, msg_id: str, owner: str, now: float, ttl_s: float) -> bool: ...
    def release_claim(self, msg_id: str, owner: str) -> None: ...
    def record_publish_attempt(self, msg_id: str, at: float) -> int: ...
    def publish_attempts(self, msg_id: str) -> int: ...
    def last_publish_attempt(self, msg_id: str) -> float | None: ...
    def set_agent_unavailable(self, agent: str, reason: str,
                              unavailable_until: float | None = None) -> None: ...
    def is_agent_available(self, agent: str) -> bool: ...
    def clear_agent_unavailable(self, agent: str) -> None: ...


class QuotaExhaustedError(RuntimeError):
    pass


def format_context_item(author: str, msg_id: str, text: str) -> str:
    return f"[{author} | {msg_id}] {text}"


class GitHubScheduler:
    def __init__(self, port: ArbiterPort, adapters: list[ChatAdapter], store: DiscussionStore,
                 policy: Policy, issues: list[int], poll_interval_s: float = 300,
                 step_timeout_s: int = 300, max_publish_attempts: int = 3,
                 backoff_base_s: float = 5.0, backoff_max_s: float = 300.0,
                 claim_ttl_s: float | None = None, time_source: Callable[[], float] | None = None,
                 owner: str | None = None) -> None:
        if (not adapters or step_timeout_s <= 0 or max_publish_attempts < 1
                or backoff_base_s <= 0 or backoff_max_s < backoff_base_s):
            raise ValueError("invalid scheduler limits or empty adapters")
        self.port, self.adapters, self.store = port, adapters, store
        self.policy, self.issues = policy, issues
        self.poll_interval_s, self.step_timeout_s = poll_interval_s, step_timeout_s
        self.max_publish_attempts = max_publish_attempts
        self.backoff_base_s, self.backoff_max_s = backoff_base_s, backoff_max_s
        self.claim_ttl_s = claim_ttl_s if claim_ttl_s is not None else step_timeout_s
        self.time_source = time_source if time_source is not None else time.time
        self.owner = owner if owner is not None else f"lane3-{uuid.uuid4().hex[:8]}"
        self.logger = logging.getLogger(__name__)

    def _required(self, name: str) -> Callable[..., object]:
        method = getattr(self.store, name, None)
        if not callable(method):
            raise RuntimeError(f"store missing required method: {name}")
        return cast(Callable[..., object], method)

    def validate_plan(self, plan: Plan) -> tuple[bool, str]:
        if (len(plan.order) + plan.per_round - 1) // plan.per_round > 3:
            return False, "max-rounds-above-3"
        for start in range(0, len(plan.order), plan.per_round):
            seen: set[str] = set()
            for agent in plan.order[start:start + plan.per_round]:
                if agent in seen:
                    return False, f"duplicate-agent-per-round:{agent}"
                seen.add(agent)
        if len(plan.order) > 12:
            return False, "too-many-slots:>12"
        return True, "ok"

    def run_once(self) -> dict[str, object]:
        results: dict[int, dict[str, object]] = {}
        for issue in self.issues:
            try:
                results[issue] = self._wake_issue(issue)
            except Exception as exc:
                self.logger.exception("wake error issue=%s agent=%s round=%s msg_id=%s", issue,
                                      None, None, None)
                results[issue] = {"issue": issue, "action": "error", "agent": None,
                                  "round": None, "step": None, "msg_id": None,
                                  "posted": False, "comment_id": None, "reason": repr(exc)}
        action = "posted" if any(r["posted"] for r in results.values()) else (
            "skipped" if results else "idle")
        return {"action": action, "issues": results}

    def _wake_issue(self, issue: int) -> dict[str, object]:
        agent: str | None = None
        round_no: int | None = None
        step: int | None = None
        mid: str | None = None

        def result(action: str, reason: str | None = None, posted: bool = False,
                   comment_id: int | None = None) -> dict[str, object]:
            self.logger.info("wake issue=%s agent=%s round=%s msg_id=%s reason=%s",
                             issue, agent, round_no, mid, reason or action)
            return {"issue": issue, "action": action, "agent": agent, "round": round_no,
                    "step": step, "msg_id": mid, "posted": posted,
                    "comment_id": comment_id, "reason": reason or action}

        info = self.port.issue_info(issue)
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
        valid, why = self.validate_plan(plan)
        if not valid:
            self.logger.error("plan rejected issue=%s reason=%s", issue, why)
            return result("plan-rejected", why)
        comments = self.port.comments(issue)
        try:
            _, board = find_board(comments, self.policy.board_app_id)
        except (ValueError, TypeError, KeyError):
            return result("invalid-board")
        index = len(board.ledger)
        if index >= len(plan.order):
            return result("already-done")
        turns = [label for label in info.labels if label.startswith("turn:")]
        if not turns:
            return result("turn-missing")
        if len(turns) != 1:
            return result("turn-ambiguous")
        turn = turns[0][5:]
        if turn not in self.policy.agents:
            return result("turn-unknown-agent")
        if turn != plan.order[index]:
            return result("turn-mismatch")
        statuses = {label for label in info.labels if label.startswith("status:")}
        if STOP_LABEL in info.labels or statuses == {"status:paused"}:
            return result("paused")
        if statuses == {"status:stalled"}:
            return result("stalled")
        if statuses == {"status:done"}:
            return result("already-done")
        if statuses != {"status:running"}:
            return result("not-running")
        agent = plan.order[index]
        adapter = next((a for a in self.adapters if a.identity() == agent), None)
        if adapter is None:
            return result("not-my-turn")
        mid = plan.expected_msg_id(index)
        round_no, step = index // plan.per_round + 1, index % plan.per_round + 1
        if self._required("is_posted")(mid):
            return result("already-posted")
        # Check the integration gap before the newer store operations.
        claim = self._required("claim")
        if not self._required("is_agent_available")(agent):
            return result("agent-unavailable-persistent")
        if not adapter.is_available():
            return result("adapter-unavailable")
        attempts = cast(int, self._required("publish_attempts")(mid))
        if attempts >= self.max_publish_attempts:
            return result("attempts-exhausted")
        last = cast(float | None, self._required("last_publish_attempt")(mid))
        if last is not None and self.time_source() - last < min(
                self.backoff_base_s * 2 ** max(attempts - 1, 0), self.backoff_max_s):
            return result("publish-backoff")
        if not claim(mid, self.owner, self.time_source(), self.claim_ttl_s):
            return result("already-claimed")
        release = self._required("release_claim")
        attribution = {strip_meta(c.body): (meta.agent, meta.msg_id)
                       for c in comments if (meta := parse_meta(c.body)) is not None}
        attribution[info.body] = ("user", f"issue-{issue}")
        slot_mid, slot_agent, slot_round, slot_step = mid, agent, round_no, step

        def generate(context: list[str], _plan: Plan) -> str | None:
            try:
                structured = [format_context_item(*attribution.get(item, ("unknown", "?")), item)
                              for item in context]
                reply = adapter.generate(structured, info.body, timeout_s=self.step_timeout_s)
                if reply is None or not reply.strip():
                    if not adapter.is_available():
                        self._required("set_agent_unavailable")(
                            slot_agent, getattr(adapter, "unavailable_reason", None)
                            or "adapter-marked-unavailable")
                    return None
                previous = plan.expected_msg_id(index - 1) if index else None
                nxt = plan.order[index + 1] if index + 1 < len(plan.order) else None
                meta = Meta(slot_agent, slot_mid, plan.task_id, issue, slot_round, slot_step,
                            previous, nxt, "github", "manual")
                return render_comment(meta, f"{slot_agent} 第{slot_round}轮", reply)
            except Exception as exc:
                if (isinstance(exc, QuotaExhaustedError) or type(exc).__name__ == "QuotaExhausted"
                        or getattr(exc, "quota_exhausted", False)):
                    try:
                        self._required("set_agent_unavailable")(slot_agent, "quota-exhausted")
                    except Exception:
                        self.logger.exception("quota persistence failed issue=%s agent=%s", issue,
                                              slot_agent)
                self.logger.exception("generator failed issue=%s agent=%s", issue, slot_agent)
                return None

        try:
            self.logger.info("wake started issue=%s agent=%s round=%s msg_id=%s", issue,
                             agent, round_no, mid)
            wake = WakeRunner(self.port, self.policy, issue, generate,
                              datetime.fromtimestamp(self.time_source(), tz=UTC)).run_once()
            reason = cast(str, wake["reason"])
            cid = cast(int | None, wake["comment_id"])
            if reason == "posted" and cid is not None:
                self._required("record_posted")(mid, cid)
            elif reason == "already-posted":
                for comment in self.port.comments(issue):
                    meta = parse_meta(comment.body)
                    if meta is not None and meta.msg_id == mid:
                        self._required("record_posted")(mid, comment.id)
                        break
            elif reason == "post-failed":
                self._required("record_publish_attempt")(mid, self.time_source())
            return result(reason, posted=cast(bool, wake["posted"]), comment_id=cid)
        finally:
            release(mid, self.owner)

    def run_forever(self, poll_interval_s: float | None = None,
                    max_iterations: int | None = None) -> None:
        interval = self.poll_interval_s if poll_interval_s is None else poll_interval_s
        errors = 0
        for_iteration = 0
        while max_iterations is None or for_iteration < max_iterations:
            for_iteration += 1
            try:
                outcome = self.run_once()
                issues = cast(dict[int, dict[str, object]], outcome["issues"])
                if any(item["action"] == "error" for item in issues.values()):
                    raise RuntimeError("issue polling failed")
            except Exception:
                errors += 1
                self.logger.exception("scheduler iteration failed")
                delay = min((interval or 1.0) * 2 ** min(errors, 60), 60.0)
            else:
                errors = 0
                delay = interval or 1.0
            time.sleep(delay)
