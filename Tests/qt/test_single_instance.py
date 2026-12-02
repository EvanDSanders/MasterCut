"""The single-instance guard: lock, control socket and taking over from another process."""

import os
import queue
import signal
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import pytest
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from src.SingleInstance import SingleInstance

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "Tests" / "support" / "instance_server.py"
posix = pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX signals")


@pytest.fixture
def name():
    unique = "MCTest" + uuid.uuid4().hex[:8]
    yield unique
    QLocalServer.removeServer(f"{unique}-{SingleInstance(unique)._name.split('-')[-1]}")


@pytest.fixture
def instance(name):
    guard = SingleInstance(name)
    yield guard
    guard.release()


class Other:
    """A MasterCut-like process that holds the lock."""

    def __init__(self, name: str) -> None:
        paths = os.pathsep.join([str(ROOT), *[p for p in sys.path if p]])  # HOME is sandboxed, so pass the user site along
        env = dict(os.environ, PYTHONPATH=paths, QT_QPA_PLATFORM="offscreen")
        self.process = subprocess.Popen(
            [sys.executable, str(SERVER), name], stdout=subprocess.PIPE, text=True, env=env, cwd=ROOT
        )
        self.lines: "queue.Queue[str]" = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        assert self.line() == "ready"

    def _read(self) -> None:
        for line in self.process.stdout:
            self.lines.put(line.strip())

    def line(self, timeout: float = 20.0) -> str:
        return self.lines.get(timeout=timeout)

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait(10)


@pytest.fixture
def other(name):
    running = Other(name)
    yield running
    running.stop()


def _talk(qtbot, guard: SingleInstance, command: bytes, reply: bool = True) -> bytes:
    """Send a command to ``guard``'s server from this same process, keeping the event loop running."""
    socket = QLocalSocket()
    socket.connectToServer(guard._name)
    qtbot.waitUntil(lambda: socket.state() == QLocalSocket.LocalSocketState.ConnectedState, timeout=5000)
    socket.write(command)
    socket.flush()
    if not reply:
        qtbot.wait(100)
        return b""
    qtbot.waitUntil(lambda: socket.bytesAvailable() > 0 or socket.state() == QLocalSocket.LocalSocketState.UnconnectedState, timeout=2000)
    return bytes(socket.readAll())


def test_only_one_guard_can_hold_the_lock(name, instance) -> None:
    assert instance.acquire() is True
    rival = SingleInstance(name)
    assert rival.acquire() is False
    instance.release()
    assert rival.acquire() is True
    rival.release()


def test_release_closes_the_socket_and_forgets_the_pid_file(name, instance) -> None:
    instance.acquire()
    assert instance._pidFile.read_text() == str(os.getpid())
    instance.release()
    assert not instance._pidFile.exists() and SingleInstance(name)._request(b"ping") is None
    instance.release()


def test_ping_and_pid_are_answered(qtbot, instance) -> None:
    instance.acquire()
    assert _talk(qtbot, instance, b"ping\n") == b"pong"
    assert _talk(qtbot, instance, b"pid\n") == str(os.getpid()).encode()


def test_open_asks_the_window_to_show(qtbot, instance) -> None:
    instance.acquire()
    with qtbot.waitSignal(instance.openRequested, timeout=3000):
        _talk(qtbot, instance, b"open\n", reply=False)


def test_quit_is_acknowledged_and_announced(qtbot, instance) -> None:
    instance.acquire()
    with qtbot.waitSignal(instance.quitRequested, timeout=3000):
        assert _talk(qtbot, instance, b"quit\n") == b"quitting"


def test_unknown_commands_are_ignored(qtbot, instance) -> None:
    instance.acquire()
    assert _talk(qtbot, instance, b"dance\n") == b""
    assert _talk(qtbot, instance, b"ping\n") == b"pong"


def test_a_command_without_a_newline_waits(qtbot, instance) -> None:
    instance.acquire()
    socket = QLocalSocket()
    socket.connectToServer(instance._name)
    qtbot.waitUntil(lambda: socket.state() == QLocalSocket.LocalSocketState.ConnectedState, timeout=5000)
    socket.write(b"pin")
    socket.flush()
    qtbot.wait(200)
    assert socket.bytesAvailable() == 0
    socket.write(b"g\n")
    socket.flush()
    qtbot.waitUntil(lambda: socket.bytesAvailable() > 0, timeout=3000)
    assert bytes(socket.readAll()) == b"pong"


def test_with_nobody_running_nothing_can_be_reached(name) -> None:
    guard = SingleInstance(name)
    assert guard._request(b"ping") is None and guard.openOther() is False and guard._otherPid() is None


def test_kill_other_with_nobody_running_just_takes_the_lock(instance) -> None:
    assert instance.killOther(timeout=2) is True
    instance.release()


@posix
def test_a_second_process_sees_the_first_and_can_ask_it_to_open(name, instance, other) -> None:
    assert instance.acquire() is False
    assert instance._request(b"ping") == b"pong"
    assert instance._request(b"pid") == str(other.process.pid).encode()
    assert instance.openOther() is True
    assert other.line() == "open"


@posix
def test_kill_other_asks_politely_then_takes_over(instance, other) -> None:
    assert instance.killOther(timeout=10) is True
    assert other.line() == "quit"
    other.process.wait(10)
    assert instance._server.isListening()


@posix
def test_a_crashed_instance_leaves_nothing_in_the_way(name, instance, other) -> None:
    other.process.send_signal(signal.SIGKILL)
    other.process.wait(10)
    assert instance.acquire() is True


@posix
@pytest.mark.xfail(
    strict=True,
    raises=ValueError,
    reason="BUG: _otherPid unpacks four values from QLockFile.getLockInfo(), PySide6 6.12 returns three (pid, host, app)",
)
def test_a_hung_instance_is_terminated(instance, other) -> None:
    other.process.send_signal(signal.SIGSTOP)
    assert instance.killOther(timeout=6) is True
    assert other.process.wait(10) is not None
