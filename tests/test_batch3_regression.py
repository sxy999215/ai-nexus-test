from __future__ import annotations

import pytest

from ai_nexus.arbiter import PlanError, parse_plan
from ai_nexus.protocol import parse_meta
from test_arbiter import BODY, POLICY, msg


def test_duplicate_plan_blocks_rejected() -> None:
    with pytest.raises(PlanError):
        parse_plan(BODY + BODY, POLICY)


def test_duplicate_json_key_rejected() -> None:
    with pytest.raises(PlanError):
        parse_plan('```ai-nexus-plan\n{"protocol":1,"protocol":1,"task_id":"t",'
                   '"order":["claude"]}\n```', POLICY)


def test_metadata_must_start_comment() -> None:
    assert parse_meta('prefix ' + msg(1, 'claude', 1, 1).body) is None


def test_bool_protocol_rejected() -> None:
    with pytest.raises(PlanError):
        parse_plan('```ai-nexus-plan\n{"protocol":true,"task_id":"t",'
                   '"order":["claude"]}\n```', POLICY)
