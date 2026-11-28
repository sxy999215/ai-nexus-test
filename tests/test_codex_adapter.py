"""Tests for CodexAdapter, using fake CLI scripts only.

No test here calls the real Codex CLI; the real-CLI observation is recorded
in docs/G2-CODEX-ADAPTER.md instead.
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

from ai_nexus.codex_adapter import CodexAdapter

_OK_BODY = 'import sys\nprint("STUB-REPLY")\n'
_FAIL_BODY = "import sys\nsys.exit(3)\n"
_SLEEP_BODY = "import time\ntime.sleep(30)\n"
_QUOTA_BODY = 'import sys\nprint("quota exceeded", file=sys.stderr)\nsys.exit(1)\n'
_EMPTY_BODY = ""
_CAPTURE_BODY = (
    "import os\nimport sys\n"
    "Path = __import__('pathlib').Path\n"
    "Path(os.environ['CODEX_STUB_CAPTURE']).write_text(sys.argv[-1], encoding='utf-8')\n"
    "print('CAPTURED')\n"
)


def _make_stub(tmp_path: Path, name: str, body: str) -> str:
    path = tmp_path / name
    path.write_text(f"#!{sys.executable}\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(path)


def test_identity_is_codex(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "ok.py", _OK_BODY))
    assert adapter.identity() == "codex"


def test_available_initially_when_cli_exists(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "ok.py", _OK_BODY))
    assert adapter.is_available()
    assert adapter.unavailable_reason is None


def test_missing_cli_is_unavailable_and_generates_nothing(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=str(tmp_path / "no-such-cli"))
    assert not adapter.is_available()
    assert adapter.unavailable_reason == "cli-missing"
    assert adapter.generate(["ctx"], "task") is None


def test_env_var_selects_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stub = _make_stub(tmp_path, "ok.py", _OK_BODY)
    monkeypatch.setenv("AI_NEXUS_CODEX_CLI", stub)
    adapter = CodexAdapter()
    assert adapter.generate([], "hi") == "STUB-REPLY"
    assert adapter.is_available()


def test_ok_stub_returns_reply_and_stays_available(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "ok.py", _OK_BODY))
    assert adapter.generate(["c1"], "task") == "STUB-REPLY"
    assert adapter.is_available()


def test_nonzero_exit_returns_none_and_marks_unavailable(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "fail.py", _FAIL_BODY))
    assert adapter.generate([], "task") is None
    assert not adapter.is_available()
    assert adapter.unavailable_reason == "exit:3"


def test_timeout_returns_none_and_marks_unavailable(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "sleep.py", _SLEEP_BODY))
    assert adapter.generate([], "task", timeout_s=0.2) is None
    assert not adapter.is_available()
    assert adapter.unavailable_reason == "timeout"


def test_quota_stderr_marks_reason_quota(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "quota.py", _QUOTA_BODY))
    assert adapter.generate([], "task") is None
    assert not adapter.is_available()
    assert adapter.unavailable_reason == "quota"


def test_empty_output_returns_none_not_empty_string(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "empty.py", _EMPTY_BODY))
    assert adapter.generate([], "task") is None
    assert not adapter.is_available()
    assert adapter.unavailable_reason == "empty-output"


def test_unavailable_adapter_does_not_invoke_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = tmp_path / "called.txt"
    monkeypatch.setenv("CODEX_STUB_CAPTURE", str(capture))
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "cap.py", _CAPTURE_BODY))
    assert adapter.generate([], "first") == "CAPTURED"
    assert capture.exists()
    capture.unlink()
    # Force the adapter unavailable, then generate must not touch the CLI.
    adapter._mark_unavailable("test")  # noqa: SLF001 - white-box check of short-circuit
    assert adapter.generate([], "second") is None
    assert not capture.exists()


def test_prompt_contains_only_passed_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = tmp_path / "prompt.txt"
    monkeypatch.setenv("CODEX_STUB_CAPTURE", str(capture))
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "cap.py", _CAPTURE_BODY))
    reply = adapter.generate(["alpha context", "beta context"], "TASK-SENTINEL")
    assert reply == "CAPTURED"
    prompt = capture.read_text(encoding="utf-8")
    assert "TASK-SENTINEL" in prompt
    assert "alpha context" in prompt
    assert "beta context" in prompt
    assert "HISTORY-SECRET-NEVER-PASSED" not in prompt
    assert "围绕用户的问题进行讨论" in prompt


def test_reset_availability_restores_use(tmp_path: Path) -> None:
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "fail.py", _FAIL_BODY))
    assert adapter.generate([], "task") is None
    assert not adapter.is_available()
    adapter.reset_availability()
    assert adapter.is_available()
    assert adapter.unavailable_reason is None


def test_cli_path_arg_beats_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_NEXUS_CODEX_CLI", str(tmp_path / "no-such-cli"))
    adapter = CodexAdapter(cli_path=_make_stub(tmp_path, "ok.py", _OK_BODY))
    assert adapter.is_available()
    assert adapter.generate([], "hi") == "STUB-REPLY"
    assert os.environ["AI_NEXUS_CODEX_CLI"] == str(tmp_path / "no-such-cli")
