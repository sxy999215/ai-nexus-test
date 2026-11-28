"""G1 workflow: two Muses, two rounds, one message per participant per round.

Round 1 is independent analysis: each agent sees only the issue body.
Round 2 is cross review: each agent sees every round-1 message.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_ROUNDS = 2


@dataclass(frozen=True)
class PlanStep:
    seq: int
    round: int
    step: int
    agent: str
    mode: str  # "independent" | "cross_review"
    heading: str


AGENT_TITLES = {"muse-a": "Muse A", "muse-b": "Muse B", "claude": "Claude", "chatgpt": "ChatGPT"}
MODE_TITLES = {"independent": "独立分析", "cross_review": "交叉审查"}
ROUND_TITLES = {1: "第一轮", 2: "第二轮"}


def two_muse_plan(agents: tuple[str, str] = ("muse-a", "muse-b")) -> list[PlanStep]:
    plan: list[PlanStep] = []
    for round_no, mode in ((1, "independent"), (2, "cross_review")):
        for step_no, agent in enumerate(agents, start=1):
            heading = (
                f"{AGENT_TITLES.get(agent, agent)}｜"
                f"{ROUND_TITLES[round_no]}{MODE_TITLES[mode]}"
            )
            plan.append(PlanStep(len(plan) + 1, round_no, step_no, agent, mode, heading))
    assert max(p.round for p in plan) <= MAX_ROUNDS
    return plan


def visible_rounds(mode: str, round_no: int) -> set[int]:
    """Which earlier rounds an agent may read. Round 1 reads none."""
    if mode == "independent":
        return set()
    return set(range(1, round_no))
