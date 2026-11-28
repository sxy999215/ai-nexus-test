"""Comment metadata protocol (protocols/message.md).

The hidden HTML block is for structured parsing only. It is never used as
proof of identity: the scheduler's own records decide who wrote what.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

PROTOCOL_VERSION = 1
_META_RE = re.compile(r"<!--\s*ai-nexus:\s*(\{.*?\})\s*-->", re.DOTALL)


@dataclass(frozen=True)
class Meta:
    agent: str
    msg_id: str
    task_id: str
    issue_id: int
    round: int
    step: int
    reply_to: str | None
    next: str | None
    origin: str
    lease_id: str
    version: int = PROTOCOL_VERSION


def make_msg_id(task_id: str, round_no: int, step: int, agent: str) -> str:
    """Deterministic id: the same step keeps the same msg_id on every retry."""
    return f"{task_id}-r{round_no}-s{step}-{agent}"


def render_comment(meta: Meta, heading: str, body: str) -> str:
    data = asdict(meta)
    ordered = {"version": data.pop("version"), **data}
    block = json.dumps(ordered, ensure_ascii=False, indent=2)
    return f"<!-- ai-nexus:\n{block}\n-->\n\n**{heading}**\n\n{body.strip()}\n"


def parse_meta(text: str) -> Meta | None:
    """Return the metadata of a comment, or None when absent or malformed."""
    match = _META_RE.search(text)
    if match is None:
        return None
    try:
        data = json.loads(match.group(1))
        return Meta(**data)
    except (json.JSONDecodeError, TypeError):
        return None


def strip_meta(text: str) -> str:
    return _META_RE.sub("", text).strip()
