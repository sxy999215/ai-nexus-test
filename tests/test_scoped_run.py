"""Tests for ai_nexus.scoped_run.

No real systemd is touched: fake ``systemd-run`` / ``systemctl`` scripts stand
in. The fake treats "every process whose environment carries
AI_NEXUS_SCOPED_JOB=<unit>" as the scope's cgroup, which is what a real cgroup
guarantees: a daemon that setsid()s away is still a member.
"""

from __future__ import annotations

import contextlib
import os
import signal
import stat
import sys
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from ai_nexus.scoped_run import JOB_ENV, ScopedRunner, find_pids_with_env, iter_env_values

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs /proc")

PREFIX = "agytest-"

FAKE_SYSTEMD_RUN = textwrap.dedent(
    """\
    #!{py}
    import json, os, sys, time
    state = os.environ["FAKE_SYSTEMD_STATE"]
    args = sys.argv[1:]
    with open(os.path.join(state, "calls.log"), "a") as fh:
        fh.write(json.dumps(["systemd-run", *args]) + "\\n")
    sep = args.index("--")
    opts, cmd = args[:sep], args[sep + 1:]
    assert "--scope" in opts
    unit = next(a.split("=", 1)[1] for a in opts if a.startswith("--unit="))
    assert os.environ.get("{env}") == unit, "runner must tag the child env"
    with open(os.path.join(state, unit + ".scope"), "w") as fh:
        fh.write(str(int(time.monotonic() * 1_000_000)))
    os.execvp(cmd[0], cmd)
    """
)

FAKE_SYSTEMCTL = textwrap.dedent(
    """\
    #!{py}
    import fnmatch, json, os, signal, sys, time
    state = os.environ["FAKE_SYSTEMD_STATE"]
    args = sys.argv[1:]
    with open(os.path.join(state, "calls.log"), "a") as fh:
        fh.write(json.dumps(["systemctl", *args]) + "\\n")

    def members(unit):
        name = unit[: -len(".scope")]
        out = []
        for p in os.listdir("/proc"):
            if not p.isdigit():
                continue
            try:
                env = open(f"/proc/{{p}}/environ", "rb").read().split(b"\\0")
                st = open(f"/proc/{{p}}/stat", "rb").read().rsplit(b")", 1)[1].split()[0]
            except OSError:
                continue
            if st == b"Z":
                continue
            if ("{env}=" + name).encode() in env:
                out.append(int(p))
        return out

    def kill_all(unit, sig):
        for pid in members(unit):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass

    cmd = args[0]
    if cmd == "stop":
        unit = args[1]
        if os.environ.get("FAKE_STOP_NOOP") != "1":
            kill_all(unit, signal.SIGTERM)
            end = time.monotonic() + 2
            while members(unit) and time.monotonic() < end:
                time.sleep(0.05)
            kill_all(unit, signal.SIGKILL)
            time.sleep(0.1)
            try:
                os.remove(os.path.join(state, unit))
            except FileNotFoundError:
                pass
    elif cmd == "kill":
        unit = args[-1]
        kill_all(unit, signal.SIGKILL)
        time.sleep(0.1)
        try:
            os.remove(os.path.join(state, unit))
        except FileNotFoundError:
            pass
    elif cmd == "is-active":
        unit = args[1]
        alive = os.path.exists(os.path.join(state, unit)) and members(unit)
        print("active" if alive else "inactive")
    elif cmd == "list-units":
        pattern = args[-1]
        for f in sorted(os.listdir(state)):
            if f.endswith(".scope") and fnmatch.fnmatch(f, pattern):
                print(f"{{f}} loaded active running {{f}}")
    elif cmd == "show":
        unit = args[-1]
        try:
            print(open(os.path.join(state, unit)).read().strip())
        except FileNotFoundError:
            print("0")
    else:
        sys.exit(1)
    """
)

# A command that behaves like agy+Gradle: it starts a detached "daemon"
# (new session, so killpg of the launcher does not reach it) and then hangs.
HANGING_WITH_DAEMON = [
    "bash",
    "-c",
    "setsid bash -c 'exec sleep 300' </dev/null >/dev/null 2>&1 & echo started; sleep 300",
]


def _write_exe(path: Path, body: str) -> None:
    path.write_text(body.format(py=sys.executable, env=JOB_ENV))
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    state = tmp_path / "systemd"
    state.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _write_exe(bindir / "systemd-run", FAKE_SYSTEMD_RUN)
    _write_exe(bindir / "systemctl", FAKE_SYSTEMCTL)
    monkeypatch.setenv("FAKE_SYSTEMD_STATE", str(state))
    yield bindir
    _kill_leftovers()


@pytest.fixture(autouse=True)
def _always_clean() -> Iterator[None]:
    yield
    _kill_leftovers()


def _kill_leftovers() -> None:
    for pid, value in iter_env_values(JOB_ENV):
        if value.startswith(PREFIX) and pid != os.getpid():
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


def _systemd_runner(bindir: Path) -> ScopedRunner:
    return ScopedRunner(
        prefix=PREFIX,
        use_systemd=True,
        systemd_run=str(bindir / "systemd-run"),
        systemctl=str(bindir / "systemctl"),
        stop_timeout_s=3,
    )


def _wait_for_members(unit: str, n: int, timeout: float = 5.0) -> list[int]:
    end = time.monotonic() + timeout
    pids: list[int] = []
    while time.monotonic() < end:
        pids = find_pids_with_env(JOB_ENV, unit)
        if len(pids) >= n:
            return pids
        time.sleep(0.05)
    return pids


def _calls(bindir: Path) -> list[list[str]]:
    import json

    log = Path(os.environ["FAKE_SYSTEMD_STATE"]) / "calls.log"
    return [json.loads(line) for line in log.read_text().splitlines()]


# --------------------------------------------------------------------- tests


def test_normal_completion_writes_exit_marker(fake: Path, tmp_path: Path) -> None:
    runner = _systemd_runner(fake)
    result = tmp_path / "result.txt"
    job = runner.start(["bash", "-c", "echo hello from agy; exit 3"], str(result))

    assert job.mode == "systemd"
    assert runner.wait(job, timeout_s=10, poll_s=0.05) == 3
    text = result.read_text()
    assert "hello from agy" in text
    assert text.rstrip().endswith("EXIT:3")

    assert runner.stop(job) is True
    run_call = next(c for c in _calls(fake) if c[0] == "systemd-run")
    assert "--scope" in run_call
    assert f"--unit={job.unit}" in run_call
    assert "MemoryMax=1200M" in run_call
    assert "MemorySwapMax=0" in run_call
    assert ["systemctl", "stop", f"{job.unit}.scope"] in _calls(fake)


def test_timeout_kills_detached_daemon(fake: Path, tmp_path: Path) -> None:
    runner = _systemd_runner(fake)
    job = runner.start(HANGING_WITH_DAEMON, str(tmp_path / "r.txt"))
    pids = _wait_for_members(job.unit, 3)
    assert len(pids) >= 3, "bash wrapper + command + detached daemon expected"

    t0 = time.monotonic()
    assert runner.wait(job, timeout_s=0.5, poll_s=0.05) is None
    assert time.monotonic() - t0 < 3

    assert runner.stop(job) is True
    assert find_pids_with_env(JOB_ENV, job.unit) == []
    assert job.proc.poll() is not None


def test_stop_falls_back_to_sigkill(
    fake: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = _systemd_runner(fake)
    job = runner.start(HANGING_WITH_DAEMON, str(tmp_path / "r.txt"))
    _wait_for_members(job.unit, 3)

    monkeypatch.setenv("FAKE_STOP_NOOP", "1")  # "systemctl stop" does nothing
    assert runner.stop(job) is True
    assert ["systemctl", "kill", "--signal=SIGKILL", f"{job.unit}.scope"] in _calls(fake)
    assert find_pids_with_env(JOB_ENV, job.unit) == []


def test_cleanup_stale_stops_only_old_scopes(fake: Path, tmp_path: Path) -> None:
    runner = _systemd_runner(fake)
    old = runner.start(HANGING_WITH_DAEMON, str(tmp_path / "old.txt"), unit=PREFIX + "old")
    new = runner.start(HANGING_WITH_DAEMON, str(tmp_path / "new.txt"), unit=PREFIX + "new")
    _wait_for_members(old.unit, 3)
    _wait_for_members(new.unit, 3)

    # Pretend the old scope started 30 s ago (kept small: a fresh container's
    # CLOCK_MONOTONIC may be only minutes old).
    state = Path(os.environ["FAKE_SYSTEMD_STATE"])
    (state / f"{old.unit}.scope").write_text(str(int((time.monotonic() - 30) * 1_000_000)))

    assert sorted(runner.list_units()) == [new.unit, old.unit]
    assert runner.cleanup_stale(max_age_s=20) == [old.unit]
    assert find_pids_with_env(JOB_ENV, old.unit) == []
    assert find_pids_with_env(JOB_ENV, new.unit) != []

    assert runner.cleanup_stale(max_age_s=0) == [new.unit]
    assert find_pids_with_env(JOB_ENV, new.unit) == []
    for job in (old, new):
        job.proc.wait(timeout=5)


def test_no_systemd_fallback_kills_group_and_detached_daemon(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING"):
        runner = ScopedRunner(prefix=PREFIX, use_systemd=False, stop_timeout_s=2)
    assert "falling back to setsid+killpg" in caplog.text

    result = tmp_path / "r.txt"
    job = runner.start(HANGING_WITH_DAEMON, str(result))
    assert job.mode == "setsid"
    pids = _wait_for_members(job.unit, 3)
    assert len(pids) >= 3
    assert runner.wait(job, timeout_s=0.3, poll_s=0.05) is None

    assert runner.stop(job) is True
    assert find_pids_with_env(JOB_ENV, job.unit) == []


def test_no_systemd_fallback_normal_completion(tmp_path: Path) -> None:
    runner = ScopedRunner(prefix=PREFIX, use_systemd=False)
    result = tmp_path / "r.txt"
    job = runner.start(["bash", "-c", "printf 'ok\\n'"], str(result))
    assert runner.wait(job, timeout_s=10, poll_s=0.05) == 0
    assert runner.stop(job) is True
    assert result.read_text().splitlines() == ["ok", "EXIT:0"]


def test_no_systemd_cleanup_stale_sweeps_by_env(tmp_path: Path) -> None:
    runner = ScopedRunner(prefix=PREFIX, use_systemd=False, stop_timeout_s=2)
    job = runner.start(HANGING_WITH_DAEMON, str(tmp_path / "r.txt"))
    _wait_for_members(job.unit, 3)
    assert runner.cleanup_stale(max_age_s=600) == []  # age unknown: left alone
    assert runner.cleanup_stale(max_age_s=0) == [job.unit]
    assert find_pids_with_env(JOB_ENV, job.unit) == []
    job.proc.wait(timeout=5)


def test_read_exit_ignores_marker_not_on_last_line(tmp_path: Path) -> None:
    p = tmp_path / "r.txt"
    p.write_text("EXIT:0\nmodel said something else\n")
    assert ScopedRunner.read_exit(str(p)) is None
    p.write_text("output\nEXIT:137\n")
    assert ScopedRunner.read_exit(str(p)) == 137
    assert ScopedRunner.read_exit(str(tmp_path / "missing")) is None


def test_rejects_unsafe_unit_names() -> None:
    with pytest.raises(ValueError):
        ScopedRunner(prefix="bad prefix", use_systemd=False)
    runner = ScopedRunner(prefix=PREFIX, use_systemd=False)
    with pytest.raises(ValueError):
        runner.start(["true"], "/dev/null", unit="agy-x; rm -rf /")
