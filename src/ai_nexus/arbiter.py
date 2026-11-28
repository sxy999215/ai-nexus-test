"""Rule arbiter, run by GitHub Actions. The only component allowed to move `turn:`.

Deterministic and stateless: the verdict is recomputed from the whole comment
history on every run, so duplicate events, re-runs, missed triggers caught by
the scheduled sweep, and restarts all converge to the same labels. Comment text
is never interpreted, only the metadata block and GitHub-provided fields, so
there is nothing for a prompt injection to talk to.

This is after-the-fact arbitration: it cannot stop a bad comment from being
posted, it can only refuse to count it and say so.

The plan lives in the issue body:

    ```ai-nexus-plan
    {"task_id": "task-003", "order": ["claude", "chatgpt", "claude", "chatgpt"],
     "trusted_authors": ["sxy999215"],
     "agent_apps": {"claude": "claude-github-mcp-connector",
                    "chatgpt": "chatgpt-codex-connector"}}
    ```

Identity: `agent` in the metadata is a claim. When `agent_apps` is given, the
claim must match `performed_via_github_app`, which GitHub sets itself and a
commenter cannot forge. Without `agent_apps` only the author check applies.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field

from .github_port import Comment, GitHubPort, RestGitHub
from .protocol import make_msg_id, parse_meta

_PLAN_RE = re.compile(r"```ai-nexus-plan\s*(\{.*?\})\s*```", re.DOTALL)
NOTICE_MARK = "<!-- ai-nexus-arbiter:"
BOT = "github-actions[bot]"


@dataclass(frozen=True)
class Plan:
    task_id: str
    order: tuple[str, ...]
    trusted_authors: frozenset[str]
    per_round: int
    agent_apps: dict[str, str] = field(default_factory=dict)

    def expected_msg_id(self, index: int) -> str:
        round_no, step = index // self.per_round + 1, index % self.per_round + 1
        return make_msg_id(self.task_id, round_no, step, self.order[index])


@dataclass
class Verdict:
    accepted: list[int] = field(default_factory=list)
    rejected: list[tuple[int, str]] = field(default_factory=list)
    next_agent: str | None = None

    @property
    def done(self) -> bool:
        return self.next_agent is None

    def labels(self) -> list[str]:
        if self.done:
            return ["status:done"]
        return ["status:running", f"turn:{self.next_agent}"]


def parse_plan(issue_body: str) -> Plan | None:
    match = _PLAN_RE.search(issue_body)
    if match is None:
        return None
    data = json.loads(match.group(1))
    order = tuple(data["order"])
    per_round = int(data.get("per_round", len(dict.fromkeys(order))))
    return Plan(data["task_id"], order, frozenset(data["trusted_authors"]), per_round,
                dict(data.get("agent_apps", {})))


def arbitrate(plan: Plan, comments: list[Comment]) -> Verdict:
    """Walk comments oldest first; the first valid comment for each slot wins."""
    verdict = Verdict()
    index = 0
    for c in comments:
        if c.author == BOT:
            continue
        meta = parse_meta(c.body)
        if meta is None or meta.task_id != plan.task_id:
            continue  # human chat or another task: not part of the protocol
        reason = _reject_reason(plan, index, c, meta.agent, meta.msg_id)
        if reason:
            verdict.rejected.append((c.id, reason))
            continue
        verdict.accepted.append(c.id)
        index += 1
    verdict.next_agent = plan.order[index] if index < len(plan.order) else None
    return verdict


def _reject_reason(plan: Plan, index: int, c: Comment, agent: str, msg_id: str) -> str:
    if c.author not in plan.trusted_authors:
        return f"author {c.author!r} is not trusted"
    if plan.agent_apps and c.app != plan.agent_apps.get(agent):
        return f"claims agent {agent!r} but was posted via app {c.app!r}"
    if index >= len(plan.order):
        return "task already finished"
    if agent != plan.order[index]:
        return f"not {agent}'s turn (expected {plan.order[index]})"
    if msg_id != plan.expected_msg_id(index):
        return f"msg_id {msg_id!r} is not the expected {plan.expected_msg_id(index)!r}"
    return ""


def already_reported(comments: list[Comment]) -> set[int]:
    seen: set[int] = set()
    for c in comments:
        if c.author == BOT and c.body.startswith(NOTICE_MARK):
            seen.update(int(x) for x in re.findall(r"#(\d+)", c.body.split("-->")[0]))
    return seen


def notice(rejected: list[tuple[int, str]]) -> str:
    ids = " ".join(f"#{cid}" for cid, _ in rejected)
    lines = [f"- comment {cid}: {reason}" for cid, reason in rejected]
    return (f"{NOTICE_MARK} {ids} -->\n**仲裁：以下评论不计入讨论**\n\n"
            + "\n".join(lines) + "\n")


def run_issue(gh: GitHubPort, issue: int) -> dict[str, object]:
    plan = parse_plan(gh.issue_body(issue))
    if plan is None:
        return {"issue": issue, "skipped": "no ai-nexus-plan block"}
    comments = gh.comments(issue)
    verdict = arbitrate(plan, comments)
    gh.set_managed_labels(issue, verdict.labels())
    reported = already_reported(comments)
    new = [(cid, r) for cid, r in verdict.rejected if cid not in reported]
    if new:
        gh.post_comment(issue, notice(new))
    return {
        "issue": issue,
        "seen": [{"id": c.id, "author": c.author, "app": c.app} for c in comments],
        "accepted": verdict.accepted,
        "rejected": verdict.rejected,
        "labels": verdict.labels(),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ai-nexus-arbiter")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--issue", type=int, help="one issue; omit to sweep all open issues")
    a = ap.parse_args(argv)
    owner, name = a.repo.split("/")
    gh = RestGitHub(owner, name)
    issues = [a.issue] if a.issue else gh.open_issues()
    for n in issues:
        print(json.dumps(run_issue(gh, n), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
