"""Local JSON-lines wake event format and read/write tools.

This module is independent of the wake executor; the scheduler will decide later
whether to adopt it. Cost budget limits are proposals awaiting approval, not rules.
"""

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Any


def _integer(value: object, minimum: int | None = None) -> bool:
    return type(value) is int and (minimum is None or value >= minimum)


def _number(value: object) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and value >= 0 and math.isfinite(value))


def append_record(path: str | Path, record: dict[str, Any]) -> None:
    """Validate and append one UTF-8 JSON line."""
    if record.get("trigger_source") not in ("人工", "官方定时任务", "Muse 调度"):
        raise ValueError("invalid trigger_source")
    timestamp = record.get("triggered_at")
    try:
        if not isinstance(timestamp, str) or datetime.fromisoformat(timestamp).utcoffset() is None:
            raise ValueError("invalid timestamp")
    except ValueError as exc:
        raise ValueError("invalid triggered_at") from exc
    for key in ("task_id", "agent"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise ValueError(f"invalid {key}")
    for key, minimum in (("issue", None), ("round", 1), ("step", 1)):
        if not _integer(record.get(key), minimum):
            raise ValueError(f"invalid {key}")
    result = record.get("result")
    if not isinstance(result, str) or not (result == "已发" or result.startswith("已停")):
        raise ValueError("invalid result")
    if "comment_id" in record and (result != "已发" or not _integer(record["comment_id"])):
        raise ValueError("invalid comment_id")
    if "latency_ms" in record and not _integer(record["latency_ms"], 0):
        raise ValueError("invalid latency_ms")
    if "error" in record and not isinstance(record["error"], str):
        raise ValueError("invalid error")
    if "cost" in record:
        cost = record["cost"]
        if not isinstance(cost, dict) or not cost.keys() <= {"tokens", "fee"}:
            raise ValueError("invalid cost")
        if ("tokens" in cost and not _integer(cost["tokens"], 0)) or (
            "fee" in cost and not _number(cost["fee"])
        ):
            raise ValueError("invalid cost")
    try:
        line = json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n"
    except (TypeError, ValueError) as exc:
        raise ValueError("record is not JSON serializable") from exc
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as stream:
        stream.write(line)


def read_records(path: str | Path) -> tuple[list[dict[str, Any]], int]:
    """Read object lines, skipping malformed or non-object lines."""
    records: list[dict[str, Any]] = []
    skipped = 0
    try:
        with Path(path).open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    skipped += 1
                    continue
                if isinstance(value, dict):
                    records.append(value)
                else:
                    skipped += 1
    except FileNotFoundError:
        pass
    return records, skipped


def check_budget(records: list[dict[str, Any]], budget: dict[str, Any]) -> dict[str, Any]:
    """Sum costs and recommend a halt if either proposed limit is exceeded."""
    if not budget.keys() <= {"max_tokens", "max_fee"}:
        raise ValueError("invalid budget key")
    if ("max_tokens" in budget and not _integer(budget["max_tokens"], 0)) or (
        "max_fee" in budget and not _number(budget["max_fee"])
    ):
        raise ValueError("invalid budget limit")
    costs = []
    for item in records:
        cost = item.get("cost")
        if cost is None:
            cost = {}
        if not isinstance(cost, dict) or not cost.keys() <= {"tokens", "fee"}:
            raise ValueError("invalid cost")
        if ("tokens" in cost and not _integer(cost["tokens"], 0)) or (
            "fee" in cost and not _number(cost["fee"])
        ):
            raise ValueError("invalid cost")
        costs.append(cost)
    tokens = sum(cost.get("tokens", 0) for cost in costs)
    fee = float(sum(cost.get("fee", 0) for cost in costs))
    over = ("max_tokens" in budget and tokens > budget["max_tokens"]) or (
        "max_fee" in budget and fee > budget["max_fee"]
    )
    return {"over_budget": over, "total_tokens": tokens, "total_fee": fee,
            "recommendation": "halt: over budget, await human decision" if over else "ok"}
