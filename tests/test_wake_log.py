"""Local wake log validation and fault handling."""

import json

import pytest
from typing import Any

from ai_nexus.wake_log import append_record, check_budget, read_records


def record() -> dict[str, Any]:
    return {"trigger_source": "人工", "triggered_at": "2026-11-28T11:00:00+00:00",
            "task_id": "t1", "issue": 4, "round": 1, "step": 1, "agent": "codex",
            "result": "已发", "comment_id": 42, "latency_ms": 10,
            "cost": {"tokens": 100, "fee": 1.5}}


def test_round_trip_complete_records(tmp_path):  # type: ignore[no-untyped-def]
    path = tmp_path / "nested" / "wake.jsonl"
    first = record()
    second = {**record(), "trigger_source": "Muse 调度", "step": 2}
    append_record(path, first)
    append_record(str(path), second)
    assert read_records(path) == ([first, second], 0)
    assert "人工" in path.read_text(encoding="utf-8")


def test_corrupt_and_non_object_lines_are_counted_but_blank_is_not(tmp_path):  # type: ignore[no-untyped-def]
    path = tmp_path / "log"
    path.write_text(json.dumps(record()) + "\n{bad\n[]\n\n" + json.dumps({"raw": 1}) + "\n",
                    encoding="utf-8")
    assert read_records(path) == ([record(), {"raw": 1}], 2)


def test_budget_within_limits_totals():  # type: ignore[no-untyped-def]
    result = check_budget([record(), {"cost": {"tokens": 5, "fee": 0.25}}, {}],
                          {"max_tokens": 105, "max_fee": 1.75})
    assert result == {"over_budget": False, "total_tokens": 105, "total_fee": 1.75,
                      "recommendation": "ok"}


@pytest.mark.parametrize("budget", [{"max_tokens": 99}, {"max_fee": 1.0}])
def test_budget_exceeded_halts_for_human(budget):  # type: ignore[no-untyped-def]
    result = check_budget([record()], budget)
    assert result["over_budget"] is True
    assert "halt" in result["recommendation"]
    assert "human" in result["recommendation"]


@pytest.mark.parametrize("field", ["task_id", "triggered_at", "result"])
def test_missing_required_field_never_writes(tmp_path, field):  # type: ignore[no-untyped-def]
    path = tmp_path / "log"
    bad = record()
    del bad[field]
    with pytest.raises(ValueError):
        append_record(path, bad)
    assert not path.exists() or path.read_bytes() == b""


@pytest.mark.parametrize("changes", [
    {"trigger_source": "其他"}, {"result": "失败"}, {"result": "已停：令牌已变"},
    {"triggered_at": "invalid"}, {"triggered_at": "2026-11-28T11:00:00"},
    {"task_id": ""}, {"agent": ""}, {"issue": True}, {"round": 0}, {"step": 0},
    {"latency_ms": -1}, {"cost": {"tokens": -1}}, {"cost": {"fee": -1}},
    {"cost": {"unknown": 1}}, {"error": 3}, {"comment_id": "42"},
])
def test_invalid_values_never_append(tmp_path, changes):  # type: ignore[no-untyped-def]
    path = tmp_path / "log"
    path.write_text("existing\n", encoding="utf-8")
    with pytest.raises(ValueError):
        append_record(path, {**record(), **changes})
    assert path.read_text(encoding="utf-8") == "existing\n"


def test_stopped_record_without_comment_is_allowed(tmp_path):  # type: ignore[no-untyped-def]
    item = record()
    del item["comment_id"]
    item["result"] = "已停：额度耗尽"
    append_record(tmp_path / "log", item)
    assert read_records(tmp_path / "log") == ([item], 0)


def test_missing_file_reads_empty(tmp_path):  # type: ignore[no-untyped-def]
    assert read_records(tmp_path / "missing") == ([], 0)


def test_empty_budget_has_no_limit():  # type: ignore[no-untyped-def]
    result = check_budget([record()], {})
    assert result["over_budget"] is False
    assert result["recommendation"] == "ok"


@pytest.mark.parametrize("budget", [{"other": 1}, {"max_tokens": -1}, {"max_fee": -1},
                                    {"max_tokens": 1.5}, {"max_fee": True}])
def test_invalid_budget_is_rejected(budget):  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        check_budget([], budget)


@pytest.mark.parametrize("cost", ["x", [1], {"tokens": "1"}, {"fee": -1},
                                  {"unknown": 1}, {"tokens": True},
                                  {"fee": float("inf")}])
def test_budget_rejects_invalid_record_cost_before_summing(cost):  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="^invalid cost$"):
        check_budget([record(), {"cost": cost}], {})


def test_budget_treats_missing_and_none_cost_as_empty():  # type: ignore[no-untyped-def]
    assert check_budget([{}, {"cost": None}], {}) == {
        "over_budget": False, "total_tokens": 0, "total_fee": 0.0,
        "recommendation": "ok",
    }
