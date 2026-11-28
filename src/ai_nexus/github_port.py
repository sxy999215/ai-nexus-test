"""GitHub access behind a small interface.

FakeGitHub is used by tests and supports fault injection.
RestGitHub talks to the real REST API with a token from the environment;
it runs inside GitHub Actions for the arbiter (see protocols/architecture.md).
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

MANAGED_PREFIXES = ("status:", "turn:")


@dataclass(frozen=True)
class Comment:
    id: int
    body: str
    author: str = ""
    app: str | None = None  # performed_via_github_app.slug, set by GitHub itself
    created_at: str = ""    # ISO 8601 from GitHub
    app_id: int | None = None


@dataclass(frozen=True)
class IssueInfo:
    body: str
    author: str
    state: str
    labels: frozenset[str]
    created_at: str


class GitHubPort(Protocol):
    def issue_body(self, issue: int) -> str: ...
    def comments(self, issue: int) -> list[Comment]: ...
    def post_comment(self, issue: int, body: str) -> int: ...
    def set_managed_labels(self, issue: int, labels: list[str]) -> None: ...


class ArbiterPort(GitHubPort, Protocol):
    def issue_info(self, issue: int) -> IssueInfo: ...
    def update_comment(self, comment_id: int, body: str) -> None: ...


class PostLostAck(Exception):
    """The comment was stored by GitHub but the client never saw the reply."""


@dataclass
class FakeGitHub:
    bodies: dict[int, str] = field(default_factory=dict)
    store: dict[int, list[Comment]] = field(default_factory=dict)
    labels: dict[int, set[str]] = field(default_factory=dict)
    next_id: int = 1000
    fail_next_post: str | None = None  # None | "error" | "lost_ack"
    posts: int = 0
    poster: str = "bot"  # login GitHub shows for comments this client posts
    infos: dict[int, IssueInfo] = field(default_factory=dict)
    clock: str = "2026-11-28T10:00:00Z"

    def issue_body(self, issue: int) -> str:
        return self.bodies[issue]

    def comments(self, issue: int) -> list[Comment]:
        return list(self.store.get(issue, []))

    def post_comment(self, issue: int, body: str) -> int:
        mode, self.fail_next_post = self.fail_next_post, None
        if mode == "error":
            raise ConnectionError("injected: post failed before reaching GitHub")
        self.next_id += 1
        self.posts += 1
        self.store.setdefault(issue, []).append(
            Comment(self.next_id, body, self.poster, None, self.clock,
                    15368 if self.poster == "github-actions[bot]" else None))
        if mode == "lost_ack":
            raise PostLostAck("injected: comment saved, reply lost")
        return self.next_id

    def set_managed_labels(self, issue: int, labels: list[str]) -> None:
        keep = {x for x in self.labels.get(issue, set()) if not x.startswith(MANAGED_PREFIXES)}
        self.labels[issue] = keep | set(labels)

    def issue_info(self, issue: int) -> IssueInfo:
        base = self.infos[issue]
        return IssueInfo(self.bodies.get(issue, base.body), base.author, base.state,
                         frozenset(self.labels.get(issue, set())), base.created_at)

    def update_comment(self, comment_id: int, body: str) -> None:
        for issue, comments in self.store.items():
            self.store[issue] = [Comment(c.id, body, c.author, c.app, c.created_at, c.app_id)
                                 if c.id == comment_id else c for c in comments]


class RestGitHub:
    """Minimal REST client. Token comes from AI_NEXUS_GITHUB_TOKEN, never from git."""

    def __init__(self, owner: str, repo: str, token_env: str = "AI_NEXUS_GITHUB_TOKEN"):
        token = os.environ.get(token_env)
        if not token:
            raise RuntimeError(f"{token_env} is not set")
        self._base = f"https://api.github.com/repos/{owner}/{repo}"
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _call(self, method: str, path: str, data: object | None = None) -> object:
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self._base + path, body, self._headers, method=method)
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        return json.loads(raw) if raw else None

    def issue_body(self, issue: int) -> str:
        data = self._call("GET", f"/issues/{issue}")
        assert isinstance(data, dict)
        return str(data.get("body") or "")

    def comments(self, issue: int) -> list[Comment]:
        # Identity comes from timeline commented events, keyed by comment ID.
        identities: dict[int, tuple[str | None, int | None]] = {}
        page = 1
        while True:
            events = self._call("GET", f"/issues/{issue}/timeline?per_page=100&page={page}")
            if not isinstance(events, list):
                raise ValueError("invalid timeline response")
            for event in events:
                if event.get("event") != "commented":
                    continue
                app = event.get("performed_via_github_app") or {}
                app_id = app.get("id")
                identity = (app.get("slug"), app_id if type(app_id) is int else None)
                cid = event["id"]
                if cid in identities and identities[cid] != identity:
                    raise ValueError("conflicting timeline identity")
                identities[cid] = identity
            if len(events) < 100:
                break
            page += 1
        out: list[Comment] = []
        page = 1
        while True:
            data = self._call("GET", f"/issues/{issue}/comments?per_page=100&page={page}")
            assert isinstance(data, list)
            for c in data:
                slug, app_id = identities.get(c["id"], (None, None))
                out.append(Comment(c["id"], c["body"], c["user"]["login"], slug,
                                   c.get("created_at", ""), app_id))
            if len(data) < 100:
                return out
            page += 1

    def post_comment(self, issue: int, body: str) -> int:
        data = self._call("POST", f"/issues/{issue}/comments", {"body": body})
        assert isinstance(data, dict)
        return int(data["id"])

    def issue_info(self, issue: int) -> IssueInfo:
        d = self._call("GET", f"/issues/{issue}")
        assert isinstance(d, dict)
        return IssueInfo(str(d.get("body") or ""), d["user"]["login"], d["state"],
                         frozenset(x["name"] for x in d.get("labels", [])), d["created_at"])

    def update_comment(self, comment_id: int, body: str) -> None:
        self._call("PATCH", f"/issues/comments/{comment_id}", {"body": body})

    def open_issues(self) -> list[int]:
        data = self._call("GET", "/issues?state=open&per_page=100")
        assert isinstance(data, list)
        return [int(i["number"]) for i in data if "pull_request" not in i]

    def set_managed_labels(self, issue: int, labels: list[str]) -> None:
        data = self._call("GET", f"/issues/{issue}/labels")
        assert isinstance(data, list)
        keep = [x["name"] for x in data if not x["name"].startswith(MANAGED_PREFIXES)]
        self._call("PUT", f"/issues/{issue}/labels", {"labels": keep + labels})
