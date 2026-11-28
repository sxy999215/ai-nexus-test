from dataclasses import asdict, replace
import json

import pytest

from ai_nexus.arbiter import run_issue
from ai_nexus.github_port import Comment, FakeGitHub, IssueInfo, RestGitHub
from ai_nexus.protocol import make_msg_id, parse_meta
from test_arbiter import BODY, POLICY, T0, fake, msg, run, ts


def test_plan_drift_halts_visibly() -> None:
    gh = fake()
    run(gh)
    gh.bodies[4] = BODY.replace('"turn_timeout_minutes": 60', '"turn_timeout_minutes": 61')
    assert run(gh).get('halted')
    assert gh.labels[4] == {'status:halted'}
    assert 'plan mismatch' in gh.comments(4)[0].body


def test_unregistered_app_is_rejected() -> None:
    gh = fake(replace(msg(1, 'claude', 1, 1), app_id=None))
    assert run(gh)['ledger'] == []


@pytest.mark.parametrize('app_id', [None, 999])
def test_unregistered_agent_is_rejected(app_id: int | None) -> None:
    body = BODY.replace('["claude", "chatgpt", "claude", "chatgpt"]',
                        '["muse", "chatgpt", "muse", "chatgpt"]')
    comment = replace(msg(1, 'muse', 1, 1), app='unrelated-app', app_id=app_id)
    meta = parse_meta(comment.body)
    assert meta is not None and meta.msg_id == make_msg_id('t9', 1, 1, 'muse')
    gh = FakeGitHub(bodies={4: body}, store={4: [comment]}, poster='github-actions[bot]',
                    infos={4: IssueInfo(body, 'owner', 'open', frozenset(), ts(0))})
    result = run(gh)
    assert result['ledger'] == []
    rejected = result['rejected']
    assert isinstance(rejected, dict) and 1 in rejected


@pytest.mark.parametrize('field,value', [
    ('issue_id', 99), ('round', 2), ('step', 2), ('reply_to', 'wrong'),
    ('next', 'wrong'), ('task_id', 'other'), ('lease_id', 'other'), ('agent', 'unknown'),
    ('version', 2),
])
def test_invalid_metadata_rejected(field: str, value: object) -> None:
    c = msg(1, 'claude', 1, 1)
    meta = parse_meta(c.body)
    assert meta is not None
    data = asdict(meta)
    data[field] = value
    c = replace(c, body='<!-- ai-nexus: ' + json.dumps(data) + ' -->')
    gh = fake(c)
    result = run_issue(gh, 4, POLICY, T0)
    assert result['ledger'] == []
    rejected = result['rejected']
    assert isinstance(rejected, dict) and 1 in rejected


def test_rest_uses_timeline_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('TEST_GH_TOKEN', 'x')
    gh = RestGitHub('o', 'r', 'TEST_GH_TOKEN')
    def call(method: str, path: str, data: object = None) -> object:
        if '/timeline?' in path:
            return [{'event': 'commented', 'id': 5,
                     'performed_via_github_app': {'id': 1144995, 'slug': 'app'}}]
        return [{'id': 5, 'body': 'x', 'user': {'login': 'owner'}, 'created_at': 't'}]
    monkeypatch.setattr(gh, '_call', call)
    c = gh.comments(4)[0]
    assert c.app_id == 1144995 and c.app == 'app'


def test_board_contains_plan_digest() -> None:
    gh = fake()
    run(gh)
    raw = gh.comments(4)[0].body.split('<!-- ai-nexus-board: ', 1)[1].split(' -->', 1)[0]
    state = json.loads(raw)
    assert len(state['plan_hash']) == 64 and state['plan_version'] == 1


@pytest.mark.parametrize('before,after', [
    ('"task_id": "t9"', '"task_id": "t10"'),
    ('["claude", "chatgpt", "claude", "chatgpt"]', '["chatgpt", "claude"]'),
    ('"turn_timeout_minutes": 60', '"turn_timeout_minutes": 61'),
])
def test_plan_fields_frozen(before: str, after: str) -> None:
    gh = fake()
    run(gh)
    gh.bodies[4] = BODY.replace(before, after)
    assert run(gh).get('halted') == 'plan mismatch'


def test_repeated_invalid_plan_halt_is_idempotent() -> None:
    gh = fake()
    run(gh)
    gh.bodies[4] = BODY + BODY
    assert run(gh).get('halted') == 'invalid plan'
    before = gh.comments(4), set(gh.labels[4])
    assert run(gh).get('halted') == 'invalid plan'
    assert (gh.comments(4), gh.labels[4]) == before


def test_legacy_plan_migration_discloses_limit() -> None:
    gh = fake()
    run(gh)
    board = gh.comments(4)[0]
    raw, tail = board.body.split(' -->', 1)
    state = json.loads(raw.split('<!-- ai-nexus-board: ', 1)[1])
    del state['plan_hash'], state['plan_version']
    gh.update_comment(board.id, '<!-- ai-nexus-board: ' + json.dumps(state) + ' -->' + tail)
    result = run(gh)
    assert 'cannot be proven' in str(result['migration'])
    assert 'plan_hash' in gh.comments(4)[0].body


def test_forged_bot_board_halts() -> None:
    gh = fake(Comment(10, '<!-- ai-nexus-board: {} -->', 'github-actions[bot]', None, '', None))
    assert run(gh).get('halted') == 'invalid board'
    assert len(gh.comments(4)) == 1


def test_timeline_missing_identity_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('TEST_GH_TOKEN', 'x')
    gh = RestGitHub('o', 'r', 'TEST_GH_TOKEN')
    def call(method: str, path: str, data: object = None) -> object:
        if '/timeline?' in path:
            return []
        return [{'id': 5, 'body': 'x', 'user': {'login': 'owner'},
                 'performed_via_github_app': {'id': 2853652}, 'created_at': 't'}]
    monkeypatch.setattr(gh, '_call', call)
    assert gh.comments(4)[0].app_id is None
