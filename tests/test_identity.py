from pathlib import Path
from typing import Any

import pytest

from ai_nexus.identity import (
    AgentIdentity,
    IdentityRegistry,
    MultichatAuthError,
    MultichatClient,
    TokenStore,
    get_token_or_login,
    honest_status_table,
    login,
    provision,
    refresh_token,
)


class FakeClient(MultichatClient):
    def __init__(self, token: str = "fake-token-1") -> None:
        super().__init__("http://fake")
        self.token = token
        self.logged_out: list[str] = []
        self.calls = 0

    def register(self, username: str, nickname: str, password: str) -> dict[str, Any]:
        self.calls += 1
        return {"token": self.token, "me": {"uid": 42, "username": username, "nickname": nickname}}

    def login(self, username: str, password: str) -> dict[str, Any]:
        self.calls += 1
        return {"token": self.token, "me": {"uid": 42, "username": username, "nickname": "TestBot"}}

    def logout(self, token: str) -> None:
        self.logged_out.append(token)


class RetryClient(FakeClient):
    def login(self, username: str, password: str) -> dict[str, Any]:
        if self.calls == 0:
            self.calls += 1
            raise MultichatAuthError(401, "unauthorized")
        return super().login(username, password)


class FailingClient(FakeClient):
    def login(self, username: str, password: str) -> dict[str, Any]:
        raise MultichatAuthError(401, "unauthorized")


def test_registry_and_permissions(tmp_path: Path) -> None:
    path = tmp_path / "identities.json"
    registry = IdentityRegistry(path)
    first = AgentIdentity("z", "z", "Z", None, "unconnected", "pending")
    second = AgentIdentity("a", "a", "A", 42, "connected", "ok")
    registry.upsert(first)
    registry.upsert(second)
    loaded = IdentityRegistry(path)
    assert loaded.get("z") == first
    assert loaded.get("a") == second
    assert loaded.list_all() == [second, first]
    assert path.stat().st_mode & 0o777 == 0o600
    path.chmod(0o644)
    loaded.load()
    assert path.stat().st_mode & 0o777 == 0o600
    token_path = tmp_path / "tokens.json"
    TokenStore(token_path).store_token("a", "fake")
    assert token_path.stat().st_mode & 0o777 == 0o600


def test_provision_and_dry_run(tmp_path: Path) -> None:
    registry = IdentityRegistry(tmp_path / "registry")
    tokens = TokenStore(tmp_path / "tokens")
    client = FakeClient()
    plan = provision(
        "testbot", "TestBot", "SECRET-password", client=client, registry=registry, tokens=tokens
    )
    assert plan["username"] == "testbot" and "SECRET" not in str(plan)
    assert client.calls == 0 and not registry.path.exists() and not tokens.path.exists()
    result = provision(
        "testbot",
        "TestBot",
        "fake-password",
        client=client,
        registry=registry,
        tokens=tokens,
        dry_run=False,
    )
    identity = registry.get("testbot")
    assert identity is not None and identity.multichat_uid == 42 and identity.status == "connected"
    assert tokens.get_token("testbot") == "fake-token-1"
    assert "fake-token-1" not in str(result)


def test_login_and_refresh(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    tokens = TokenStore(tmp_path / "tokens")
    registry = IdentityRegistry(tmp_path / "registry")
    client = FakeClient("SECRET-TOKEN-xyz-123")
    assert (
        login("bot", "fake-password", client=client, tokens=tokens, registry=registry)
        == client.token
    )
    retry = RetryClient("new-fake-token")
    assert (
        refresh_token("bot", "bot", "fake-password", client=retry, tokens=tokens, registry=registry)
        == "new-fake-token"
    )
    assert retry.logged_out == ["SECRET-TOKEN-xyz-123"]
    assert "SECRET-TOKEN-xyz-123" not in caplog.text
    # Login-first rotation: two failed logins must leave the old token intact.
    failing = FailingClient("never-used")
    with pytest.raises(MultichatAuthError):
        refresh_token("bot", "bot", "fake-password", client=failing, tokens=tokens,
                      registry=registry)
    assert tokens.get_token("bot") == "new-fake-token"
    assert failing.logged_out == []
    empty = TokenStore(tmp_path / "other")
    assert (
        get_token_or_login("bot", "bot", "fake-password", client=client, tokens=empty)
        == client.token
    )
    assert empty.get_token("bot") == client.token


def test_honest_status() -> None:
    identities = honest_status_table()
    assert [i.agent for i in identities if i.status == "connected"] == ["codex"]
    assert all(i.multichat_uid is None and i.reason for i in identities)
    assert all(i.status == "unconnected" for i in identities if i.agent != "codex")
