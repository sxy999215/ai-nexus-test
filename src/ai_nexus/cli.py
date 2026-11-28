"""Step-by-step CLI for a supervised executor that relays GitHub calls.

Same store and runner functions as tick(); only the GitHub I/O is done by the
operator (in G1: Claude through the official GitHub MCP connector).

  python -m ai_nexus.cli init      --task T --issue N
  python -m ai_nexus.cli claim     --task T --agent A --owner O
  python -m ai_nexus.cli check     --task T --lease L --comments F --trusted LOGIN
  python -m ai_nexus.cli context   --task T --lease L --issue-body F --comments F
  python -m ai_nexus.cli save      --task T --lease L --text F
  python -m ai_nexus.cli render    --task T --lease L
  python -m ai_nexus.cli published --task T --lease L --comment-id ID
  python -m ai_nexus.cli status    --task T
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .github_port import Comment
from .protocol import strip_meta
from .runner import _require_legacy_enabled, build_context, comment_for, find_posted
from .store import Store
from .workflow import two_muse_plan


def _comments(path: str) -> list[Comment]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Comment(int(c["id"]), c["body"], c.get("author", "")) for c in data]


def _out(obj: object) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ai-nexus")
    ap.add_argument("cmd")
    ap.add_argument("--db", default="state/nexus.db")
    for opt in ("task", "agent", "owner", "lease", "comments", "trusted",
                "issue-body", "text"):
        ap.add_argument(f"--{opt}")
    ap.add_argument("--issue", type=int)
    ap.add_argument("--comment-id", type=int)
    ap.add_argument("--ttl", type=float, default=900.0)
    ap.add_argument("--agents", default="muse-a,muse-b", help="two agents, comma separated")
    a = ap.parse_args(argv)

    if a.cmd in {"init", "claim", "check", "context", "save", "render", "published"}:
        try:
            _require_legacy_enabled()
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            return 2

    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    store = Store(a.db)
    now = time.time()

    if a.cmd == "init":
        first, second = a.agents.split(",")
        store.create_task(a.task, a.issue, two_muse_plan((first, second)), now)
        _out({"task": a.task})
        return 0
    if a.cmd == "status":
        _out({
            "task": dict(store.task(a.task)),
            "steps": [{"seq": s.seq, "agent": s.agent, "state": s.state,
                       "msg_id": s.msg_id, "comment_id": s.comment_id}
                      for s in store.steps(a.task)],
        })
        return 0
    if a.cmd == "claim":
        lease = store.claim(a.task, a.agent, a.owner, now, a.ttl)
        if lease is None:
            _out({"claimed": False})
            return 0
        step = store.step(a.task, lease.seq)
        _out({"claimed": True, "lease": lease.lease_id, "seq": lease.seq,
              "state": lease.state_at_claim, "msg_id": step.msg_id,
              "needs_model": lease.state_at_claim == "CLAIMED"})
        return 0

    lease = store.load_lease(a.task, a.lease)
    if a.cmd == "check":
        step = store.step(a.task, lease.seq)
        posted = find_posted(step, _comments(a.comments), frozenset({a.trusted}))
        if posted is None:
            _out({"already_posted": False, "state": step.state})
            return 0
        store.recover_published(lease, posted.id, strip_meta(posted.body), now)
        nxt = store.handoff(lease, now)
        _out({"already_posted": True, "comment_id": posted.id, "next": nxt})
        return 0
    if a.cmd == "context":
        step = store.step(a.task, lease.seq)
        body = Path(a.issue_body).read_text(encoding="utf-8")
        print(build_context(store, step, body, _comments(a.comments)))
        return 0
    if a.cmd == "save":
        store.mark_running(lease, now)
        store.save_result(lease, Path(a.text).read_text(encoding="utf-8"), time.time(),
                          model_called=True)
        _out({"saved": True})
        return 0
    if a.cmd == "render":
        print(comment_for(store, lease), end="")
        return 0
    if a.cmd == "published":
        store.mark_published(lease, a.comment_id, now)
        nxt = store.handoff(lease, now)
        _out({"next": nxt})
        return 0
    print(f"unknown command {a.cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
