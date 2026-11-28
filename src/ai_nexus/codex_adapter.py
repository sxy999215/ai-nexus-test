"""Codex adapter for AI Nexus G2 lane 1.

Calls the Codex CLI (``codex exec``) as a subprocess and returns its reply,
or ``None`` when the call fails. A failed call never fabricates a reply:
it marks the adapter unavailable with a recorded reason and returns ``None``,
so the scheduler can skip this agent instead of posting invented text.

The prompt contains only the system instruction, the task, and the context
the scheduler passed in. This adapter never reads group history itself.
"""

from __future__ import annotations

import os
import re
import subprocess

DEFAULT_CLI = os.path.expanduser("~/workspace/tools/codex-0.171.0/codex")
DEFAULT_MODEL = "gpt-6.1-terra"
ENV_CLI = "AI_NEXUS_CODEX_CLI"

_SYSTEM_INSTRUCTION = (
    "你是群聊讨论的一名参与者。请围绕用户的问题进行讨论，"
    "审查其他参与者的观点，纠正其中的错误，最后给出你的结论。"
    "只依据下面提供的上下文发言，不要编造上下文之外的事实。"
)

_QUOTA_PATTERN = re.compile(
    r"quota|rate[-_ ]limit|rate[-_ ]limited|429|额度|用量已满|usage limit",
    re.IGNORECASE,
)


class CodexAdapter:
    """Generate one reply via the Codex CLI.

    ``cli_path`` overrides the CLI location; otherwise the
    ``AI_NEXUS_CODEX_CLI`` environment variable wins, then the default path.
    ``workdir`` is passed to ``codex exec -C``; it defaults to the current
    working directory.
    """

    def __init__(
        self,
        cli_path: str | None = None,
        workdir: str | None = None,
        model: str = DEFAULT_MODEL,
    ) -> None:
        self._cli_path = cli_path or os.environ.get(ENV_CLI) or DEFAULT_CLI
        self._workdir = workdir or os.getcwd()
        self._model = model
        self._available = True
        self._unavailable_reason: str | None = None
        if not os.path.isfile(self._cli_path):
            self._mark_unavailable("cli-missing")

    def identity(self) -> str:
        """Return the stable identity string for this adapter."""
        return "codex"

    def is_available(self) -> bool:
        """Return whether the adapter may be used for a generation call."""
        return self._available

    @property
    def unavailable_reason(self) -> str | None:
        """Return why the adapter became unavailable, or ``None``."""
        return self._unavailable_reason

    def reset_availability(self) -> None:
        """Clear the unavailable flag (e.g. after the operator fixed the cause)."""
        self._available = True
        self._unavailable_reason = None

    def generate(
        self, context: list[str], task: str, *, timeout_s: float = 300
    ) -> str | None:
        """Ask Codex for one reply, or return ``None`` on any failure.

        The prompt holds only the system instruction, ``task``, and the
        caller-supplied ``context``. Timeout, non-zero exit, empty output,
        and CLI launch errors all return ``None`` and mark the adapter
        unavailable; nothing is invented to fill the gap.
        """
        if not self._available:
            return None
        prompt = self._build_prompt(context, task)
        argv = [
            self._cli_path,
            "exec",
            "-m",
            self._model,
            "-C",
            self._workdir,
            "-s",
            "workspace-write",
            "--skip-git-repo-check",
            prompt,
        ]
        try:
            proc = subprocess.run(
                argv,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            self._mark_unavailable("timeout")
            return None
        except OSError:
            self._mark_unavailable("cli-error")
            return None
        if proc.returncode != 0:
            if _QUOTA_PATTERN.search(proc.stderr):
                self._mark_unavailable("quota")
            else:
                self._mark_unavailable(f"exit:{proc.returncode}")
            return None
        reply = proc.stdout.strip()
        if not reply:
            if _QUOTA_PATTERN.search(proc.stderr):
                self._mark_unavailable("quota")
            else:
                self._mark_unavailable("empty-output")
            return None
        return reply

    def _mark_unavailable(self, reason: str) -> None:
        self._available = False
        self._unavailable_reason = reason

    @staticmethod
    def _build_prompt(context: list[str], task: str) -> str:
        lines = [_SYSTEM_INSTRUCTION, "", "用户的问题：", task]
        if context:
            lines.append("")
            lines.append("上下文：")
            for index, item in enumerate(context, start=1):
                lines.append(f"{index}. {item}")
        else:
            lines.append("")
            lines.append("上下文：（无）")
        return "\n".join(lines)
