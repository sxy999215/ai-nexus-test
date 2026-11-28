import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

import pytest

from ai_nexus.multichat import AuthError, BridgeError, MultichatBridge


def api(base: str, path: str, data: dict[str, Any] | None = None, token: str = "") -> Any:
    headers = {"Accept": "application/json", "X-Token": token}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    with urlopen(Request(base + path, data=body, headers=headers), timeout=5) as response:
        return json.load(response)


@pytest.fixture
def local_server(tmp_path: Path) -> Iterator[str]:
    shutil.copy('/tmp/multichat-src/mchat.py', tmp_path / 'mchat.py')
    # GET / serves index.html; without it the readiness probe never sees 200.
    shutil.copy('/tmp/multichat-src/index.html', tmp_path / 'index.html')
    (tmp_path / 'data').mkdir()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    env['MCHAT_PORT'] = str(port)
    process = subprocess.Popen(
        [sys.executable, str(tmp_path / 'mchat.py')], cwd=tmp_path, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f'http://127.0.0.1:{port}'
    try:
        deadline = time.monotonic() + 10
        while True:
            try:
                with urlopen(base + '/', timeout=1) as response:
                    assert response.status == 200
                break
            except (URLError, TimeoutError, ConnectionError):
                if time.monotonic() >= deadline or process.poll() is not None:
                    raise RuntimeError('local server failed to start') from None
                time.sleep(0.05)
        yield base
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def group(local_server: str) -> tuple[str, int]:
    first = api(local_server, '/api/register', {
        'username': 'bridgetest1', 'password': 'pw-test-1', 'nickname': 'Test 1',
    })
    second = api(local_server, '/api/register', {
        'username': 'bridgetest2', 'password': 'pw-test-2', 'nickname': 'Test 2',
    })
    api(local_server, '/api/friend_request', {'to_uid': second['me']['uid']}, first['token'])
    friends = api(local_server, '/api/friends', token=second['token'])
    api(local_server, '/api/friend_respond', {
        'req_id': friends['incoming'][0]['req_id'], 'accept': True,
    }, second['token'])
    created = api(local_server, '/api/group_create', {
        'name': 'Bridge test', 'member_uids': [second['me']['uid']],
    }, first['token'])
    assert created['added'] == 1
    return local_server, created['gid']


def test_local_flow(group: tuple[str, int]) -> None:
    base, gid = group
    conv = f'g:{gid}'
    bridge = MultichatBridge(base, conv, token='')
    assert bridge.login('bridgetest1', 'pw-test-1')
    me = bridge.whoami()
    assert me['username'] == 'bridgetest1'
    assert any(item['gid'] == gid for item in bridge.list_groups())
    first = bridge.send(text='  first  ')
    second = bridge.send(text='second')
    assert isinstance(first, int) and isinstance(second, int)
    history = bridge.history()
    assert [m['id'] for m in history] == [first, second]
    for message in history:
        fields = {'id', 'conv', 'sender', 'sender_name', 'type', 'text', 'img', 'ts'}
        assert fields <= message.keys()
        assert message['conv'] == conv and message['sender'] == me['uid']
    assert [m['text'] for m in history] == ['first', 'second']
    assert [m['id'] for m in bridge.history(before=second)] == [first]
    third = bridge.send(text='third')
    assert [m['id'] for m in bridge.poll_updates(second)] == [third]
    assert bridge.mark_read() == third


def test_auth_and_validation(group: tuple[str, int]) -> None:
    base, gid = group
    bridge = MultichatBridge(base, f'g:{gid}', token='')
    with pytest.raises(AuthError):
        bridge.whoami()
    bridge.login('bridgetest1', 'pw-test-1')
    with pytest.raises(ValueError):
        bridge.history(conv='g:999')
    with pytest.raises(ValueError):
        bridge.send(conv='g:999', text='x')
    with pytest.raises(ValueError):
        bridge.mark_read(conv='g:999')
    with pytest.raises(BridgeError, match='空消息'):
        bridge.send(text='  ')


@pytest.mark.parametrize('always_fail', [False, True])
def test_retry(always_fail: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    count = 0

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            nonlocal count
            count += 1
            self.send_response(500 if always_fail or count == 1 else 200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'err': 'temporary'} if always_fail or count == 1 else {
                'me': {'uid': 1, 'username': 'stub', 'nickname': 'Stub'},
            }).encode())

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr('ai_nexus.multichat.time.sleep', lambda _: None)
    try:
        bridge = MultichatBridge(f'http://127.0.0.1:{server.server_port}', token='fake')
        if always_fail:
            with pytest.raises(BridgeError, match='500.*temporary'):
                bridge.whoami()
        else:
            assert bridge.whoami()['uid'] == 1
        assert count == 2
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
