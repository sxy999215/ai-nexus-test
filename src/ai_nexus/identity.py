"""Identity metadata and separately stored Multichat session credentials."""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import contextlib


@dataclass(frozen=True)
class AgentIdentity:
    agent: str
    username: str
    nickname: str
    multichat_uid: int | None
    status: str
    reason: str

    def __post_init__(self) -> None:
        if self.status not in {"connected", "unconnected"}:
            raise ValueError("invalid identity status")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> AgentIdentity:
        return cls(**value)


def _write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".identity-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, sort_keys=True)
        os.chmod(name, 0o600)
        os.replace(name, path)
        os.chmod(path, 0o600)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _read(path: Path, key: str) -> dict[str, Any]:
    if not path.exists():
        return {}
    os.chmod(path, 0o600)
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    result: dict[str, Any] = data.get(key, {})
    return result


class IdentityRegistry:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = (
            Path(path) if path is not None else Path.home() / "workspace/ai-nexus/identities.json"
        )
        self.load()

    def load(self) -> None:
        self._agents = {
            k: AgentIdentity.from_dict(v) for k, v in _read(self.path, "agents").items()
        }

        self._unavailable = _read(self.path, "unavailable")

    def save(self) -> None:
        _write(
            self.path,
            {"version": 1, "agents": {k: v.to_dict() for k, v in self._agents.items()},
             "unavailable": self._unavailable},
        )

    def set_unavailable(
        self, agent: str, reason: str, unavailable_until: float | None = None
    ) -> None:
        self._unavailable[agent] = {"reason": reason, "until": unavailable_until}
        self.save()

    def clear_unavailable(self, agent: str) -> None:
        self._unavailable.pop(agent, None)
        self.save()

    def unavailable_reason(self, agent: str) -> str | None:
        entry = self._unavailable.get(agent)
        if entry is None:
            return None
        until = entry["until"]
        if until is not None and until <= time.time():
            self.clear_unavailable(agent)
            return None
        reason: str = entry["reason"]
        return reason

    def is_available(self, agent: str) -> bool:
        return self.unavailable_reason(agent) is None

    def get(self, agent: str) -> AgentIdentity | None:
        identity = self._agents.get(agent)
        if identity is None:
            return None
        reason = self.unavailable_reason(agent)
        if reason is not None:
            return replace(identity, status="unconnected", reason=f"unavailable: {reason}")
        return identity

    def upsert(self, identity: AgentIdentity) -> None:
        self._agents[identity.agent] = identity
        self.save()

    def remove(self, agent: str) -> None:
        self._agents.pop(agent, None)
        self.save()

    def list_all(self) -> list[AgentIdentity]:
        return [identity for k in sorted(self._agents) if (identity := self.get(k)) is not None]


class TokenStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = (
            Path(path) if path is not None else Path.home() / "workspace/ai-nexus/.tokens.json"
        )

    def get_token(self, agent: str) -> str | None:
        value = _read(self.path, "tokens").get(agent)
        return value if isinstance(value, str) else None

    def store_token(self, agent: str, token: str) -> None:
        values = _read(self.path, "tokens")
        values[agent] = token
        _write(self.path, {"version": 1, "tokens": values})

    def delete_token(self, agent: str) -> None:
        values = _read(self.path, "tokens")
        values.pop(agent, None)
        _write(self.path, {"version": 1, "tokens": values})

    def agents(self) -> list[str]:
        return sorted(_read(self.path, "tokens"))


class MultichatError(Exception):
    def __init__(self, status: int, message: str) -> None:
        self.status = status
        self.message = message
        super().__init__(f"HTTP {status}: {message}")


class MultichatAuthError(MultichatError):
    pass


class MultichatRateLimited(MultichatError):
    pass


class MultichatClient:
    def __init__(self, base_url: str = "http://8.208.101.81:8898", timeout: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _post(self, path: str, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-Token"] = token
        request = Request(
            self.base_url + path, json.dumps(payload).encode(), headers, method="POST"
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result: dict[str, Any] = json.load(response)
                return result
        except HTTPError as exc:
            try:
                body = json.loads(exc.read())
                message = str(body.get("err", "request failed"))
            except (ValueError, AttributeError):
                message = "request failed"
            # The remote error body is untrusted and can echo credentials.
            for secret in [token, payload.get("password"), payload.get("token")]:
                if isinstance(secret, str) and secret:
                    message = message.replace(secret, "[redacted]")
            error = {401: MultichatAuthError, 429: MultichatRateLimited}.get(
                exc.code, MultichatError
            )
            raise error(exc.code, message) from None

    def register(self, username: str, nickname: str, password: str) -> dict[str, Any]:
        return self._post(
            "/api/register",
            {"username": username, "nickname": nickname, "password": password},
        )

    def login(self, username: str, password: str) -> dict[str, Any]:
        return self._post("/api/login", {"username": username, "password": password})

    def logout(self, token: str) -> None:
        with contextlib.suppress(MultichatAuthError):
            self._post("/api/logout", {}, token)


def provision(
    username: str,
    nickname: str,
    password: str,
    *,
    client: MultichatClient | None = None,
    registry: IdentityRegistry | None = None,
    tokens: TokenStore | None = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    client = client or MultichatClient()
    if dry_run:
        return {
            "dry_run": True,
            "action": "register",
            "username": username,
            "nickname": nickname,
            "base_url": client.base_url,
            "steps": [
                "POST /api/register 创建账号",
                "token 存入 TokenStore（600 文件）",
                "身份写入 IdentityRegistry",
                "进群需另走好友申请 + group_add（见文档）",
            ],
        }
    result = client.register(username, nickname, password)
    uid = result["me"]["uid"]
    (registry or IdentityRegistry()).upsert(
        AgentIdentity(
            username, username, nickname, uid, "connected", "provisioned via /api/register"
        )
    )
    (tokens or TokenStore()).store_token(username, result["token"])
    return {"dry_run": False, "agent": username, "multichat_uid": uid, "status": "connected"}


def login(
    username: str,
    password: str,
    *,
    client: MultichatClient | None = None,
    registry: IdentityRegistry | None = None,
    tokens: TokenStore | None = None,
) -> str:
    result = (client or MultichatClient()).login(username, password)
    token: str = result["token"]
    (tokens or TokenStore()).store_token(username, token)
    reg = registry or IdentityRegistry()
    identity = reg.get(username)
    if identity is not None:
        reg.upsert(replace(identity, status="connected", reason="login ok"))
    return token


def refresh_token(
    agent: str,
    username: str,
    password: str,
    *,
    client: MultichatClient | None = None,
    tokens: TokenStore | None = None,
    registry: IdentityRegistry | None = None,
) -> str:
    cli, store = client or MultichatClient(), tokens or TokenStore()
    old = store.get_token(agent)
    try:
        result = cli.login(username, password)
    except MultichatAuthError:
        result = cli.login(username, password)
    token: str = result["token"]
    store.store_token(agent, token)
    # Only now that a fresh token is stored, retire the old session, so a
    # failed login can never destroy the only working token.
    if old is not None and old != token:
        with contextlib.suppress(Exception):
            cli.logout(old)
    reg = registry or IdentityRegistry()
    identity = reg.get(agent)
    if identity is not None:
        reg.upsert(replace(identity, status="connected", reason="login ok"))
    return token


def get_token_or_login(
    agent: str,
    username: str,
    password: str,
    *,
    client: MultichatClient | None = None,
    tokens: TokenStore | None = None,
) -> str:
    store = tokens or TokenStore()
    token = store.get_token(agent)
    if token is None:
        result = (client or MultichatClient()).login(username, password)
        token = result["token"]
        store.store_token(agent, token)
    return token


def honest_status_table(registry: IdentityRegistry | None = None) -> list[AgentIdentity]:
    reasons = {
        "codex": "real local call path via Codex CLI (gpt-6.1-terra) verified; multichat account "
        "NOT yet provisioned — provisioning deferred to acceptance, no production account "
        "created in this lane",
        "claude": "no verified automatic call path; quota exhausted 2026-11-28 (external blocker); "
        "no multichat account provisioned",
        "chatgpt": "scheduled-task write path unverified (CAPABILITY-MATRIX §2.4); "
        "no multichat account provisioned",
        "haiku": "no adapter and no verified call path in this repo; "
        "no multichat account provisioned",
        "muse": "no stable identity: PAT comments author as sxy999215, "
        "indistinguishable from owner "
        "(CAPABILITY-MATRIX §1.3/§1.4); no multichat account provisioned",
    }
    result = [
        AgentIdentity(k, k, k.capitalize(), None, "connected" if k == "codex" else "unconnected", v)
        for k, v in reasons.items()
    ]
    if registry is not None:
        for index, identity in enumerate(result):
            reason = registry.unavailable_reason(identity.agent)
            if reason is not None:
                result[index] = replace(
                    identity, status="unconnected", reason=f"unavailable: {reason}"
                )
    return result
