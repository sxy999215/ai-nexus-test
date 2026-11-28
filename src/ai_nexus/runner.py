"""One wake-up of one agent (instruction section 7).

The steps are split into small functions so the same code path runs both
in-process (tick) and step by step from the CLI, where a human-supervised
executor relays the GitHub calls.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from .github_port import Comment, GitHubPort, PostLostAck
from .protocol import Meta, parse_meta, render_comment, strip_meta
from .store import Lease, StaleLease, Step, Store
from .workflow import visible_rounds

Model = Callable[[str, Step, str], str]


@dataclass(frozen=True)
class TickResult:
    task_id: str
    outcome: str  # busy|done|recovered|unknown|post_failed|stale
    model_called: bool = False
    comment_id: int | None = None


def find_posted(step: Step, comments: list[Comment],
                trusted_authors: frozenset[str]) -> Comment | None:
    """A comment counts as ours only if msg_id matches AND a trusted account wrote it."""
    for c in comments:
        if c.author not in trusted_authors:
            continue
        meta = parse_meta(c.body)
        if meta is not None and meta.msg_id == step.msg_id:
            return c
    return None


def build_context(store: Store, step: Step, issue_body: str,
                  comments: list[Comment]) -> str:
    """Only messages the scheduler itself recorded count; foreign text is dropped."""
    allowed_rounds = visible_rounds(step.mode, step.round)
    published = {s.comment_id: s for s in store.steps(step.task_id)
                 if s.comment_id is not None and s.round in allowed_rounds}
    parts = [f"## 任务\n{issue_body.strip()}"]
    for c in comments:
        prior = published.get(c.id)
        if prior is not None:
            parts.append(f"## {prior.heading}\n{strip_meta(c.body)}")
    return "\n\n".join(parts)


def comment_for(store: Store, lease: Lease, origin: str = "github") -> str:
    steps = store.steps(lease.task_id)
    step = steps[lease.seq - 1]
    prev = steps[lease.seq - 2].msg_id if lease.seq > 1 else None
    nxt = steps[lease.seq].agent if lease.seq < len(steps) else None
    meta = Meta(
        agent=step.agent, msg_id=step.msg_id, task_id=step.task_id,
        issue_id=int(store.task(step.task_id)["issue_id"]),
        round=step.round, step=step.step, reply_to=prev, next=nxt,
        origin=origin, lease_id=lease.lease_id,
    )
    return render_comment(meta, step.heading, step.result_text or "")


def desired_labels(store: Store, task_id: str) -> list[str]:
    state = str(store.task(task_id)["state"])
    status = {"RUNNING": "status:running", "PAUSED": "status:paused",
              "COMPLETED": "status:done", "FAILED": "status:error",
              "CANCELLED": "status:done"}[state]
    cur = store.current_step(task_id)
    if cur is None or state != "RUNNING":
        return [status]
    return [status, f"turn:{cur.agent}"]


def run_step(store: Store, gh: GitHubPort, task_id: str, agent: str, owner: str,
             model: Model, trusted_authors: frozenset[str],
             now: Callable[[], float] = time.time) -> TickResult:
    lease = store.claim(task_id, agent, owner, now())
    if lease is None:
        return TickResult(task_id, "busy")
    issue = int(store.task(task_id)["issue_id"])
    step = store.step(task_id, lease.seq)
    comments = gh.comments(issue)

    posted = find_posted(step, comments, trusted_authors)
    if posted is not None:
        store.recover_published(lease, posted.id, strip_meta(posted.body), now())
        return _finish(store, gh, lease, issue, posted.id, "recovered", False, now)

    if step.state == "UNKNOWN":
        store.release_unknown(lease, now())
        return TickResult(task_id, "unknown")

    called = False
    if step.state == "CLAIMED":
        store.mark_running(lease, now())
        context = build_context(store, step, gh.issue_body(issue), comments)
        text = model(agent, step, context)
        called = True
        try:
            store.save_result(lease, text, now(), model_called=True)
        except StaleLease:
            # Lease ran out during the call; the next claim marks the step UNKNOWN.
            return TickResult(task_id, "stale", called)

    try:
        comment_id = gh.post_comment(issue, comment_for(store, lease))
    except (PostLostAck, ConnectionError, OSError):
        # Result stays saved; the next wake-up looks for the msg_id first.
        return TickResult(task_id, "post_failed", called)
    return _finish(store, gh, lease, issue, comment_id, "done", called, now)


def _finish(store: Store, gh: GitHubPort, lease: Lease, issue: int, comment_id: int,
            outcome: str, called: bool, now: Callable[[], float]) -> TickResult:
    if store.step(lease.task_id, lease.seq).state != "PUBLISHED":
        store.mark_published(lease, comment_id, now())
    store.handoff(lease, now())
    gh.set_managed_labels(issue, desired_labels(store, lease.task_id))
    return TickResult(lease.task_id, outcome, called, comment_id)


def tick(store: Store, gh: GitHubPort, agent: str, owner: str, model: Model,
         trusted_authors: frozenset[str],
         now: Callable[[], float] = time.time) -> list[TickResult]:
    """Return [] when nothing is waiting: the model is never called in that case."""
    return [run_step(store, gh, t, agent, owner, model, trusted_authors, now)
            for t in store.tasks_waiting_for(agent)]
