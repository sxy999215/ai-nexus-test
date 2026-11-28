import json
from dataclasses import replace

import pytest

from ai_nexus.arbiter import BOARD_MARK, BOT, Board, PlanError, find_board, parse_plan, render_board
from ai_nexus.github_port import Comment, RestGitHub
from test_arbiter import PLAN, POLICY, board_comments, fake, judge, msg, run, ts


def test_pause_freezes_and_resumes() -> None:
    gh = fake()
    gh.labels[4] = {'ai-nexus:stop'}
    assert run(gh)['ledger'] == []
    board = board_comments(gh)[0]
    gh.store[4].append(msg(1, 'claude', 1, 1))
    assert run(gh)['ledger'] == []
    assert board_comments(gh)[0] == board
    gh.labels[4].remove('ai-nexus:stop')
    assert run(gh)['ledger'] == [(1, ts(0))]
    full = judge([msg(i + 1, a, r, s) for i, (a, r, s) in enumerate([
        ('claude', 1, 1), ('chatgpt', 1, 2), ('claude', 2, 1), ('chatgpt', 2, 2)])]).board
    assert judge([], full, stopped=True).status == 'done'
    assert judge([], full).status == 'done'


@pytest.mark.parametrize('fault', ['post', 'lost_ack', 'update', 'labels'])
def test_write_fault_recovers(fault: str) -> None:
    gh = fake()
    if fault == 'update':
        run(gh)
        gh.store[4].append(msg(1, 'claude', 1, 1))
        gh.fail_next_update = True
    elif fault == 'labels':
        gh.fail_next_labels = True
    else:
        gh.fail_next_post = 'lost_ack' if fault == 'lost_ack' else 'error'
    assert run(gh).get('halted')
    assert not run(gh).get('halted')
    assert len(board_comments(gh)) == 1
    assert 'status:running' in gh.labels[4]


def test_open_issues_pagination(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('TEST_GH_TOKEN', 'x')
    gh = RestGitHub('o', 'r', 'TEST_GH_TOKEN')
    items = [{'number': i, **({'pull_request': {}} if i % 11 == 0 else {})}
             for i in range(1, 251)]
    def call(method: str, path: str, data: object = None) -> object:
        page = int(path.split('page=')[-1])
        return items[(page - 1) * 100:page * 100]
    monkeypatch.setattr(gh, '_call', call)
    assert gh.open_issues() == [i for i in range(1, 251) if i % 11]


@pytest.mark.parametrize('order', [[{}], [None], [1], 'claude'])
def test_bad_order(order: object) -> None:
    body = ('```ai-nexus-plan\n' +
            json.dumps({'protocol': 1, 'task_id': 't', 'order': order}) + '\n```')
    with pytest.raises(PlanError):
        parse_plan(body, POLICY)


@pytest.mark.parametrize('state', [
    {'ledger': [[1.5, 2]]}, {'ledger': [[1, 'bad']]}, {'rejected': {'1': 2}},
    {'hashes': {'1': 2}}, {'plan_hash': 1}, {'plan_version': True}, {'plan_migrated': 1},
])
def test_invalid_board_halts(state: dict[str, object]) -> None:
    gh = fake(Comment(100, BOARD_MARK + ' ' + json.dumps(state) + ' -->', BOT, None, ts(0), 15368))
    assert run(gh).get('halted') == 'invalid board'
    assert gh.labels[4] == {'status:halted'}
    assert 'invalid board' in gh.comments(4)[0].body


def test_original_identity_and_edit_evidence() -> None:
    c = msg(1, 'claude', 1, 1, app='original')
    gh = fake(c)
    run(gh)
    board = board_comments(gh)[0]
    _, state = find_board([board])
    assert state.identities[1]['agent'] == 'claude'
    gh.store[4] = [replace(x, body=x.body + 'edited', author='changed') if x.id == 1 else x
                   for x in gh.store[4]]
    assert run(gh).get('halted')
    body = board_comments(gh)[0].body
    assert 'original' in body and '已编辑（当前 SHA-256 前缀' in body


def test_rejected_display_bounded_and_escaped() -> None:
    board = Board(rejected={i: 'bad|`\nreason' for i in range(250)})
    text = render_board(PLAN, judge([], board), [])
    assert '250' in text and '230' in text
    assert 'bad\\|\\`' in text


def test_incremental_labels_preserve_concurrent_normal_label(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('TEST_GH_TOKEN', 'x')
    gh = RestGitHub('o', 'r', 'TEST_GH_TOKEN')
    labels = {'status:old', 'normal'}
    def call(method: str, path: str, data: object = None) -> object:
        if method == 'GET':
            result = [{'name': x} for x in labels]
            labels.add('concurrent')
            return result
        if method == 'DELETE':
            labels.remove('status:old')
        elif method == 'POST':
            assert isinstance(data, dict)
            labels.update(data['labels'])
        else:
            pytest.fail('unexpected replacement of all labels')
        return None
    monkeypatch.setattr(gh, '_call', call)
    gh.set_managed_labels(4, ['status:running'])
    assert labels == {'normal', 'concurrent', 'status:running'}


@pytest.mark.parametrize('count', [0, 20, 21, 250])
def test_rejected_limits(count: int) -> None:
    board = Board(rejected={i: f'reason-{i}' for i in range(count)})
    text = render_board(PLAN, judge([], board), [])
    assert f'拒绝记录共 {count} 条，省略 {max(0, count - 20)} 条' in text
    if count:
        assert f'reason-{count - 1}' in text
    if count > 20:
        assert '| 0 | — | — | — |' not in text


def test_unknown_plan_fields_ignored() -> None:
    body = ('```ai-nexus-plan\n' + json.dumps({'protocol': 1, 'task_id': 't',
            'order': ['claude'], 'unknown': {'anything': 1}}) + '\n```')
    assert parse_plan(body, POLICY) is not None


def test_main_continues_and_logs_failure(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import ai_nexus.arbiter as arbiter

    class Stub:
        def open_issues(self) -> list[int]:
            return [1, 2]

    monkeypatch.setattr(arbiter, 'RestGitHub', lambda *args: Stub())
    monkeypatch.setattr(arbiter.Policy, 'load', lambda path: POLICY)
    def run_stub(gh: object, issue: int, policy: object, now: object) -> dict[str, object]:
        if issue == 1:
            raise ValueError('broken')
        return {'issue': issue, 'skipped': 'invalid plan'}
    monkeypatch.setattr(arbiter, 'run_issue', run_stub)
    assert arbiter.main(['--repo', 'o/r']) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.err)['issue'] == 1
    assert json.loads(captured.out) == {'issue': 2, 'skipped': 'invalid plan'}
