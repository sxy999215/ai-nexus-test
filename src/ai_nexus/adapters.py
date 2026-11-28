"""Adapter interfaces and unconnected G3 placeholders."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .github_port import Comment, FakeGitHub


class AgentAdapter(ABC):
    """Interface for an agent's issue operations and stable identity."""

    @abstractmethod
    def read_issue(self, issue: int) -> str:
        """Return the issue body."""

    @abstractmethod
    def read_labels(self, issue: int) -> set[str]:
        """Return the issue's labels."""

    @abstractmethod
    def read_comments(self, issue: int) -> list[Comment]:
        """Return the issue's comments."""

    @abstractmethod
    def post_comment(self, issue: int, body: str) -> int:
        """Post as this adapter's identity and return the comment ID."""

    @abstractmethod
    def identity(self) -> str:
        """Return a stable identity string."""


class AdapterRegistry:
    """An in-memory mapping of names to adapters."""

    def __init__(self) -> None:
        self._adapters: dict[str, AgentAdapter] = {}

    def register(self, name: str, adapter: AgentAdapter) -> None:
        if name in self._adapters:
            raise ValueError(f"adapter already registered: {name}")
        self._adapters[name] = adapter

    def get(self, name: str) -> AgentAdapter:
        return self._adapters[name]

    def __contains__(self, name: str) -> bool:
        return name in self._adapters

    def list_names(self) -> list[str]:
        return sorted(self._adapters)


class MockAdapter(AgentAdapter):
    """Test double only. Not a real platform adapter. Must never be used for production tasks."""

    def __init__(self, fake: FakeGitHub, identity: str = "mock:0") -> None:
        self._fake = fake
        self._identity = identity

    def read_issue(self, issue: int) -> str:
        return self._fake.issue_body(issue)

    def read_labels(self, issue: int) -> set[str]:
        return set(self._fake.labels.get(issue, set()))

    def read_comments(self, issue: int) -> list[Comment]:
        return self._fake.comments(issue)

    def post_comment(self, issue: int, body: str) -> int:
        return self._fake.post_comment(issue, body)

    def identity(self) -> str:
        return self._identity


class GeminiAdapter(AgentAdapter):
    """Placeholder only. Not verified, not connected. Must NOT be used for real tasks."""

    def read_issue(self, issue: int) -> str:
        raise NotImplementedError("not verified: platform not connected")

    def read_labels(self, issue: int) -> set[str]:
        raise NotImplementedError("not verified: platform not connected")

    def read_comments(self, issue: int) -> list[Comment]:
        raise NotImplementedError("not verified: platform not connected")

    def post_comment(self, issue: int, body: str) -> int:
        raise NotImplementedError("not verified: platform not connected")

    def identity(self) -> str:
        raise NotImplementedError("not verified: platform not connected")


class GrokAdapter(AgentAdapter):
    """Placeholder only. Not verified, not connected. Must NOT be used for real tasks."""

    def read_issue(self, issue: int) -> str:
        raise NotImplementedError("not verified: platform not connected")

    def read_labels(self, issue: int) -> set[str]:
        raise NotImplementedError("not verified: platform not connected")

    def read_comments(self, issue: int) -> list[Comment]:
        raise NotImplementedError("not verified: platform not connected")

    def post_comment(self, issue: int, body: str) -> int:
        raise NotImplementedError("not verified: platform not connected")

    def identity(self) -> str:
        raise NotImplementedError("not verified: platform not connected")
