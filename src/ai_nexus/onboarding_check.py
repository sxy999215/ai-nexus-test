"""离线静态核查，不读凭据、不联网、不写真实配置。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def check_onboarding(policy_path: str | Path, agent: str) -> dict[str, Any]:
    """逐项检查策略文件中的接入登记。"""
    with open(policy_path, encoding="utf-8") as stream:
        policy = json.load(stream)
    if not isinstance(policy, dict):
        policy = {}
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, success: str, failure: str) -> None:
        checks.append({"id": name, "passed": passed, "reason": success if passed else failure})

    agents = policy.get("agents")
    add("agents_registered", isinstance(agents, list) and agent in agents,
        f"agents 含 {agent}", f"agents 缺失、不是列表或不含 {agent}")
    ids = policy.get("agent_app_ids")
    app_id = ids.get(agent) if isinstance(ids, dict) else None
    add("agent_app_id_registered", type(app_id) is int,
        f"agent_app_ids[{agent}]={app_id}", f"agent_app_ids[{agent}] 缺失或不是整数")
    apps = policy.get("agent_apps")
    app = apps.get(agent) if isinstance(apps, dict) else None
    add("agent_app_registered", isinstance(app, str) and bool(app),
        f"agent_apps[{agent}]={app}", f"agent_apps[{agent}] 缺失或不是非空字符串")
    board = policy.get("board_app_id")
    add("board_app_id_present", type(board) is int,
        f"board_app_id={board}", "board_app_id 缺失或不是整数")
    blocked = policy.get("blocked_agents", [])
    add("not_blocked", isinstance(blocked, list) and agent not in blocked,
        f"blocked_agents 不含 {agent}，当前值为 {blocked}",
        f"blocked_agents 不是列表或含 {agent}")
    return {"agent": agent, "passed": all(c["passed"] for c in checks), "checks": checks}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="离线检查接入登记")
    parser.add_argument("--policy", required=True)
    parser.add_argument("--agent", required=True)
    args = parser.parse_args(argv)
    try:
        result = check_onboarding(args.policy, args.agent)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        result = {"agent": args.agent, "passed": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
