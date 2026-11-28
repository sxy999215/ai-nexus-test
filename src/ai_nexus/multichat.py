"""A single-conversation bridge to the Multichat JSON API."""

import json
import os
import stat
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class BridgeError(Exception):
    """An HTTP API request failed."""


class AuthError(BridgeError):
    """The server rejected the current credentials."""


class MultichatBridge:
    def __init__(
        self,
        base_url: str = "http://8.208.101.81:8898",
        conv: str = "g:1",
        token: str | None = None,
        token_file: str | Path | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.conv = conv
        if token is not None:
            self._token = token
        elif token_file is not None:
            path = Path(token_file)
            if stat.S_IMODE(path.stat().st_mode) != 0o600:
                raise ValueError("token file permissions must be 600")
            with path.open(encoding="utf-8") as source:
                self._token = source.readline().strip()
        else:
            self._token = os.environ.get("MCHAT_TOKEN", "")

    def set_token(self, token: str) -> None:
        self._token = token

    def _request(
        self, path: str, data: dict[str, Any] | None = None, timeout: float = 10
    ) -> dict[str, Any]:
        headers = {"Accept": "application/json", "X-Token": self._token}
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode("utf-8")
        for attempt in range(2):
            try:
                request = Request(self.base_url + path, data=body, headers=headers)
                with urlopen(request, timeout=timeout) as response:
                    result: dict[str, Any] = json.load(response)
                    return result
            except HTTPError as exc:
                try:
                    error = json.loads(exc.read()).get("err", "")
                except (ValueError, AttributeError):
                    error = ""
                message = f"HTTP {exc.code}: {error}"
                if exc.code == 401:
                    raise AuthError(message) from exc
                if exc.code < 500 or attempt:
                    raise BridgeError(message) from exc
            except (URLError, TimeoutError, ConnectionError):
                if attempt:
                    raise
            time.sleep(2)
        raise AssertionError("unreachable")

    def _conv(self, conv: str | None) -> str:
        if conv is not None and conv != self.conv:
            raise ValueError("conversation does not match the bridge")
        return self.conv

    def login(self, username: str, password: str) -> str:
        token: str = self._request("/api/login", {"username": username, "password": password})[
            "token"
        ]
        self.set_token(token)
        return token

    def whoami(self) -> dict[str, Any]:
        result: dict[str, Any] = self._request("/api/whoami")["me"]
        return result

    def list_groups(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request("/api/groups")["groups"]
        return result

    def history(self, conv: str | None = None, before: int = 0) -> list[dict[str, Any]]:
        query = urlencode({"conv": self._conv(conv), "before": before})
        result: list[dict[str, Any]] = self._request("/api/history?" + query)["messages"]
        return result

    def send(self, conv: str | None = None, text: str = "") -> int:
        result: int = self._request(
            "/api/send", {"conv": self._conv(conv), "type": "text", "text": text}
        )["id"]
        return result

    def poll_updates(self, since: int, timeout: float = 25) -> list[dict[str, Any]]:
        query = urlencode({"since": since, "ss": 0})
        messages: list[dict[str, Any]] = self._request(
            "/api/updates?" + query, timeout=timeout + 5
        )["messages"]
        return [message for message in messages if message.get("conv") == self.conv]

    def mark_read(self, conv: str | None = None) -> int:
        result: int = self._request("/api/read", {"conv": self._conv(conv)})["last_read"]
        return result
