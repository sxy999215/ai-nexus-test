"""Run one model CLI call inside a killable, memory-capped box.

Why this exists (London OOM, 2026-12-01): the Gemini adapter launched ``agy``
with ``nohup ... &`` and, on timeout, only marked itself unavailable. The agy
process and the Gradle/Kotlin daemons it started kept running; three timeouts
stacked three of them and the 3.4 GB box thrashed until the kernel OOM killer
stepped in hours later. Killing agy's process group is not enough either:
the Gradle daemon detaches into its own session.

With systemd (the normal case) each call runs in its own transient scope::

    systemd-run --scope --unit=agy-<id> -p MemoryMax=1200M -p MemorySwapMax=0 ...

Every process forked inside, daemons included, stays in that cgroup whatever
it does with setsid or double-fork. ``stop()`` tears the whole scope down, and
the memory cap means a runaway build is OOM-killed inside its own box instead
of starving MT5 and the rest of the machine.

Without systemd we fall back to ``setsid`` + ``killpg`` and, on Linux, a sweep
of ``/proc/*/environ`` for this job's marker variable. That fallback has no
memory cap and cannot catch a process that scrubbed its environment, so it
logs a warning every time it is used.

Standard library only.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

DEFAULT_PREFIX = "agy-"
DEFAULT_MEMORY_MAX = "1200M"
JOB_ENV = "AI_NEXUS_SCOPED_JOB"
"""Environment variable set in every scoped child; its value is the unit name."""

_EXIT_RE = re.compile(r"^EXIT:(-?\d+)\s*$")
_UNIT_SAFE_RE = re.compile(r"[^A-Za-z0-9:_.\-]")


def systemd_available(systemd_run: str = "systemd-run") -> bool:
    """Return whether transient scopes can be used on this machine."""
    return shutil.which(systemd_run) is not None and os.path.isdir("/run/systemd/system")


@dataclass
class ScopedJob:
    """Handle for one launched call."""

    unit: str
    """Scope unit name without the ``.scope`` suffix, e.g. ``agy-123-456``."""
    result_path: str
    mode: str
    """``"systemd"`` or ``"setsid"``."""
    started: float
    """``time.monotonic()`` at launch."""
    proc: subprocess.Popen[bytes] = field(repr=False)

    @property
    def scope(self) -> str:
        return f"{self.unit}.scope"

    @property
    def pid(self) -> int:
        return self.proc.pid


class ScopedRunner:
    """Launch, wait for, stop and sweep scoped model calls.

    ``use_systemd=None`` auto-detects. ``systemd_run`` / ``systemctl`` may be
    paths to other executables (tests use fakes).
    """

    def __init__(
        self,
        *,
        prefix: str = DEFAULT_PREFIX,
        memory_max: str | None = DEFAULT_MEMORY_MAX,
        swap_max: str | None = "0",
        stop_timeout_s: float = 10.0,
        use_systemd: bool | None = None,
        systemd_run: str = "systemd-run",
        systemctl: str = "systemctl",
        slice_name: str | None = None,
    ) -> None:
        if not prefix or _UNIT_SAFE_RE.search(prefix):
            raise ValueError(f"invalid unit prefix: {prefix!r}")
        self.prefix = prefix
        self.memory_max = memory_max
        self.swap_max = swap_max
        self.stop_timeout_s = stop_timeout_s
        self.systemd_run = systemd_run
        self.systemctl = systemctl
        self.slice_name = slice_name
        self.use_systemd = (
            systemd_available(systemd_run) if use_systemd is None else use_systemd
        )
        if not self.use_systemd:
            log.warning(
                "scoped_run: systemd not available, falling back to setsid+killpg. "
                "No memory cap, and a daemon that detaches AND clears its "
                "environment (%s) can escape the kill.",
                JOB_ENV,
            )

    # ------------------------------------------------------------------ start

    def new_unit_name(self) -> str:
        return f"{self.prefix}{os.getpid()}-{time.time_ns() // 1_000_000}"

    def start(
        self,
        argv: Sequence[str],
        result_path: str,
        *,
        cwd: str | None = None,
        env: Mapping[str, str] | None = None,
        unit: str | None = None,
    ) -> ScopedJob:
        """Start ``argv`` in the background, output to ``result_path``.

        Like the old ``nohup bash -c '... > result 2>&1; echo EXIT:$? >> result' &``,
        the result file ends with an ``EXIT:<code>`` line once the command exits.
        """
        if not argv:
            raise ValueError("empty argv")
        unit = unit or self.new_unit_name()
        if _UNIT_SAFE_RE.search(unit):
            raise ValueError(f"invalid unit name: {unit!r}")
        child_env = dict(os.environ if env is None else env)
        child_env[JOB_ENV] = unit
        q = shlex.quote
        shell = f"{shlex.join(argv)} > {q(result_path)} 2>&1; echo EXIT:$? >> {q(result_path)}"
        inner = ["bash", "-c", shell]

        if self.use_systemd:
            cmd = [
                self.systemd_run,
                "--scope",
                "--quiet",
                "--collect",
                f"--unit={unit}",
                "-p",
                f"TimeoutStopSec={max(1, int(self.stop_timeout_s))}",
            ]
            if self.memory_max:
                cmd += ["-p", f"MemoryMax={self.memory_max}"]
            if self.swap_max is not None:
                cmd += ["-p", f"MemorySwapMax={self.swap_max}"]
            if self.slice_name:
                cmd += [f"--slice={self.slice_name}"]
            cmd += ["--", *inner]
            mode = "systemd"
        else:
            cmd = inner
            mode = "setsid"

        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=child_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        job = ScopedJob(
            unit=unit, result_path=result_path, mode=mode, started=time.monotonic(), proc=proc
        )
        log.info("scoped_run: started %s mode=%s pid=%s", unit, mode, proc.pid)
        return job

    # ------------------------------------------------------------------- wait

    @staticmethod
    def read_exit(result_path: str) -> int | None:
        """Return the code from a trailing ``EXIT:<n>`` line, else ``None``."""
        try:
            with open(result_path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 4096))
                tail = fh.read().decode("utf-8", "replace")
        except OSError:
            return None
        lines = [line for line in tail.splitlines() if line.strip()]
        if not lines:
            return None
        m = _EXIT_RE.match(lines[-1])
        return int(m.group(1)) if m else None

    def poll(self, job: ScopedJob) -> int | None:
        """Exit code if the command has finished, else ``None``.

        Uses the EXIT marker first, then the launcher's own exit status (covers
        the wrapper shell itself being killed before writing the marker).
        """
        code = self.read_exit(job.result_path)
        if code is not None:
            job.proc.poll()  # reap
            return code
        rc = job.proc.poll()
        if rc is not None:
            # Give the marker a moment to land on slow disks.
            code = self.read_exit(job.result_path)
            return code if code is not None else rc
        return None

    def wait(self, job: ScopedJob, timeout_s: float, poll_s: float = 1.0) -> int | None:
        """Block until finished (returns exit code) or ``timeout_s`` passes (``None``).

        Measured with ``time.monotonic()`` from ``job.started``. Does NOT kill on
        timeout; call :meth:`stop` (the adapter does, see DEPLOY.md).
        """
        deadline = job.started + timeout_s
        while True:
            code = self.poll(job)
            if code is not None:
                return code
            now = time.monotonic()
            if now >= deadline:
                return None
            time.sleep(min(poll_s, deadline - now))

    def elapsed(self, job: ScopedJob) -> float:
        return time.monotonic() - job.started

    # ------------------------------------------------------------------- stop

    def stop(self, job_or_unit: ScopedJob | str) -> bool:
        """Kill everything in the job's scope. Returns True if nothing is left.

        Call after a timeout AND after a normal finish: an idle Gradle daemon
        would otherwise sit in the scope for hours holding its heap.
        """
        if isinstance(job_or_unit, ScopedJob):
            job: ScopedJob | None = job_or_unit
            unit = job_or_unit.unit
            use_systemd = job_or_unit.mode == "systemd"
        else:
            job = None
            unit = job_or_unit.removesuffix(".scope")
            use_systemd = self.use_systemd
        ok = self._stop_systemd(unit) if use_systemd else self._stop_setsid(unit, job)
        if job is not None:
            self._reap(job)
        log.info("scoped_run: stopped %s clean=%s", unit, ok)
        return ok

    def _stop_systemd(self, unit: str) -> bool:
        scope = f"{unit}.scope"
        self._ctl(["stop", scope], timeout=self.stop_timeout_s + 10)
        if not self._is_active(scope):
            return True
        log.warning("scoped_run: %s still active after stop, sending SIGKILL", scope)
        self._ctl(["kill", "--signal=SIGKILL", scope], timeout=10)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if not self._is_active(scope):
                return True
            time.sleep(0.2)
        log.error("scoped_run: %s survived SIGKILL", scope)
        return False

    def _stop_setsid(self, unit: str, job: ScopedJob | None) -> bool:
        if job is not None:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(job.proc.pid, sig)
                except (ProcessLookupError, PermissionError):
                    break
                if sig == signal.SIGTERM:
                    t_end = time.monotonic() + min(self.stop_timeout_s, 5)
                    while time.monotonic() < t_end:
                        job.proc.poll()  # reap our own child so it is not a zombie
                        if not _group_alive(job.proc.pid):
                            break
                        time.sleep(0.1)
        # Detached daemons (Gradle) left the group; find them by env marker.
        pids = find_pids_with_env(JOB_ENV, unit)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    log.warning("scoped_run: no permission to kill pid %s", pid)
            if sig == signal.SIGTERM and pids:
                t_end = time.monotonic() + min(self.stop_timeout_s, 5)
                while time.monotonic() < t_end and any(_pid_alive(p) for p in pids):
                    time.sleep(0.1)
            pids = [p for p in pids if _pid_alive(p)]
        if pids:
            log.error("scoped_run: pids %s for %s survived", pids, unit)
        return not pids

    @staticmethod
    def _reap(job: ScopedJob) -> None:
        with contextlib.suppress(subprocess.TimeoutExpired):
            job.proc.wait(timeout=2)

    # ---------------------------------------------------------------- cleanup

    def list_units(self) -> list[str]:
        """Names (without ``.scope``) of loaded scopes with our prefix."""
        if not self.use_systemd:
            seen: set[str] = set()
            for _pid, value in iter_env_values(JOB_ENV):
                if value.startswith(self.prefix):
                    seen.add(value)
            return sorted(seen)
        out = self._ctl(
            [
                "list-units",
                "--type=scope",
                "--all",
                "--plain",
                "--no-legend",
                "--no-pager",
                f"{self.prefix}*",
            ],
            timeout=15,
        )
        units = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].startswith(self.prefix) and parts[0].endswith(".scope"):
                units.append(parts[0].removesuffix(".scope"))
        return units

    def unit_age(self, unit: str) -> float | None:
        """Seconds since the scope became active, or ``None`` if unknown."""
        if not self.use_systemd:
            return None
        out = self._ctl(
            ["show", "-p", "ActiveEnterTimestampMonotonic", "--value", f"{unit}.scope"],
            timeout=10,
        ).strip()
        try:
            usec = int(out)
        except ValueError:
            return None
        if usec <= 0:
            return None
        # systemd's monotonic stamp and time.monotonic() share CLOCK_MONOTONIC on Linux.
        return time.monotonic() - usec / 1_000_000

    def cleanup_stale(self, max_age_s: float) -> list[str]:
        """Stop every prefixed scope older than ``max_age_s``; return their names.

        ``max_age_s=0`` stops all of them. In setsid mode the age is unknown,
        so only ``max_age_s=0`` sweeps.
        """
        stopped = []
        for unit in self.list_units():
            age = self.unit_age(unit)
            if max_age_s > 0 and (age is None or age < max_age_s):
                continue
            log.warning("scoped_run: stopping stale %s (age=%s)", unit, age)
            self.stop(unit)
            stopped.append(unit)
        return stopped

    # ---------------------------------------------------------------- helpers

    def _ctl(self, args: list[str], timeout: float) -> str:
        try:
            proc = subprocess.run(
                [self.systemctl, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.error("scoped_run: systemctl %s failed: %s", args, exc)
            return ""
        return proc.stdout

    def _is_active(self, scope: str) -> bool:
        state = self._ctl(["is-active", scope], timeout=10).strip()
        return state in ("active", "activating", "deactivating", "reloading")


# ----------------------------------------------------------------- /proc scan


def iter_env_values(name: str) -> list[tuple[int, str]]:
    """``(pid, value)`` for every readable process that has env var ``name``."""
    found: list[tuple[int, str]] = []
    key = name.encode() + b"="
    try:
        entries = os.listdir("/proc")
    except OSError:
        return found
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/environ", "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        for item in data.split(b"\0"):
            if item.startswith(key):
                found.append((int(entry), item[len(key) :].decode("utf-8", "replace")))
                break
    return found


def find_pids_with_env(name: str, value: str) -> list[int]:
    me = os.getpid()
    return [pid for pid, v in iter_env_values(name) if v == value and pid != me]


def _pid_alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            state = fh.read().rsplit(b")", 1)[1].split()[0]
        return state != b"Z"
    except (OSError, IndexError):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
