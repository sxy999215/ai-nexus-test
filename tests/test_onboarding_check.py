"""Offline onboarding checks using temporary policies only."""

import json
from pathlib import Path

import pytest

from ai_nexus.onboarding_check import check_onboarding, main


@pytest.fixture
def policy():  # type: ignore[no-untyped-def]
    return {"agents": ["claude", "chatgpt", "muse", "codex"],
            "agent_apps": {"claude": "claude-app", "chatgpt": "chatgpt-app"},
            "agent_app_ids": {"claude": 2853652, "chatgpt": 1144995},
            "board_app_id": 15368}


def write_policy(tmp_path: Path, policy):  # type: ignore[no-untyped-def]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(policy), encoding="utf-8")
    return path


def failed(result) -> list[str]:  # type: ignore[no-untyped-def]
    return [check["id"] for check in result["checks"] if not check["passed"]]


def test_realistic_policy(tmp_path, policy):  # type: ignore[no-untyped-def]
    path = write_policy(tmp_path, policy)
    result = check_onboarding(path, "claude")
    assert result["passed"] is True
    assert [c["id"] for c in result["checks"]] == [
        "agents_registered", "agent_app_id_registered", "agent_app_registered",
        "board_app_id_present", "not_blocked"]
    assert all(c["reason"] for c in result["checks"])
    for agent in ("muse", "codex"):
        result = check_onboarding(path, agent)
        assert result["passed"] is False
        assert failed(result) == ["agent_app_id_registered", "agent_app_registered"]


@pytest.mark.parametrize(("key", "value", "expected"), [
    ("agents", [], "agents_registered"),
    ("agent_app_ids", {}, "agent_app_id_registered"),
    ("agent_apps", {}, "agent_app_registered"),
    ("board_app_id", None, "board_app_id_present"),
    ("blocked_agents", ["claude"], "not_blocked"),
])
def test_each_failure(tmp_path, policy, key, value, expected):  # type: ignore[no-untyped-def]
    policy[key] = value
    result = check_onboarding(write_policy(tmp_path, policy), "claude")
    assert result["passed"] is False
    assert failed(result) == [expected]
    assert next(c for c in result["checks"] if c["id"] == expected)["reason"]


@pytest.mark.parametrize(("key", "expected"), [
    ("agents", "agents_registered"), ("agent_app_ids", "agent_app_id_registered"),
    ("agent_apps", "agent_app_registered"), ("board_app_id", "board_app_id_present"),
])
def test_missing_keys(tmp_path, policy, key, expected):  # type: ignore[no-untyped-def]
    del policy[key]
    assert failed(check_onboarding(write_policy(tmp_path, policy), "claude")) == [expected]


@pytest.mark.parametrize("value", ["2853652", True, False])
def test_agent_id_strict(tmp_path, policy, value):  # type: ignore[no-untyped-def]
    policy["agent_app_ids"]["claude"] = value
    assert failed(check_onboarding(write_policy(tmp_path, policy), "claude")) == [
        "agent_app_id_registered"]


@pytest.mark.parametrize("value", ["15368", True, False])
def test_board_id_strict(tmp_path, policy, value):  # type: ignore[no-untyped-def]
    policy["board_app_id"] = value
    assert failed(check_onboarding(write_policy(tmp_path, policy), "claude")) == [
        "board_app_id_present"]


def test_main(tmp_path, policy, capsys):  # type: ignore[no-untyped-def]
    path = write_policy(tmp_path, policy)
    assert main(["--policy", str(path), "--agent", "claude"]) == 0
    assert len(json.loads(capsys.readouterr().out)["checks"]) == 5
    assert main(["--policy", str(path), "--agent", "unknown"]) == 1
    assert len(json.loads(capsys.readouterr().out)["checks"]) == 5
    assert main(["--policy", str(tmp_path / "missing"), "--agent", "claude"]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False


@pytest.mark.parametrize(("key", "value", "expected"), [
    ("agents", "claude", "agents_registered"),
    ("agent_app_ids", [], "agent_app_id_registered"),
    ("agent_apps", [], "agent_app_registered"),
    ("agent_apps", {"claude": ""}, "agent_app_registered"),
    ("blocked_agents", None, "not_blocked"),
    ("blocked_agents", "", "not_blocked"),
])
def test_invalid_structures(tmp_path, policy, key, value, expected):  # type: ignore[no-untyped-def]
    policy[key] = value
    result = check_onboarding(write_policy(tmp_path, policy), "claude")
    assert result["passed"] is False
    assert failed(result) == [expected]


def test_invalid_json_main(tmp_path, capsys):  # type: ignore[no-untyped-def]
    path = tmp_path / "bad.json"
    path.write_text("{broken", encoding="utf-8")
    assert main(["--policy", str(path), "--agent", "claude"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["agent"] == "claude" and result["passed"] is False
    assert result["error"]
