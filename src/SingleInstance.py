"""Single-instance guard: a per-user local socket server that doubles as a lock.

The running instance listens on a local socket and answers two commands:
``ping`` (liveness) and ``pid``, and emits ``openRequested`` on ``open``.
A pid file is kept as a fallback for killing an instance that no longer answers.
"""

import getpass
import os
import signal
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QStandardPaths, QDir, QLockFile, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket



class SingleInstance(QObject):
    """Ensures only one MasterCut runs per user and lets instances talk to each other.

    Signals:
        openRequested: Another instance asked this one to show its window.
    """

    openRequested = Signal()
    quitRequested = Signal()

    def __init__(self, name: str = "MasterCut", parent: Optional[QObject] = None) -> None:
        """Create the guard (does not acquire yet).

        Args:
            name: Base name for the socket and pid file; the user name is appended.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._name: str = f"{name}-{getpass.getuser()}"
        directory: str = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
        self._pidFile: Path = Path(directory or QDir.tempPath()) / f"{self._name}.pid"
        self._lock = QLockFile(str(self._pidFile.with_suffix(".lock")))
        self._lock.setStaleLockTime(0)
        self._server: QLocalServer = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._onConnection)

    def acquire(self) -> bool:
        """Become the running instance if none is.

        Liveness is checked by connecting first, because ``listen`` with socket
        options replaces an existing socket even if its owner is alive. A stale
        socket left by a crashed instance is removed. An instance that accepts
        connections but is hung still counts as running.

        Returns:
            True if this process now owns the instance lock.
        """
        if not self._lock.tryLock(0):
            return False
        # An older GUI version may already own the socket without holding the file lock.
        if self._request(b"ping") is not None:
            self._lock.unlock()
            return False
        QLocalServer.removeServer(self._name)
        self._listen()
        return True

    def release(self) -> None:
        """Close the control socket and release the instance lock."""
        if self._server.isListening():
            self._server.close()
            self._pidFile.unlink(missing_ok=True)
        if self._lock.isLocked():
            self._lock.unlock()

    def openOther(self) -> bool:
        """Ask the running instance to show its window.

        Returns:
            True if the request was delivered.
        """
        return self._request(b"open") is not None

    def killOther(self, timeout: float = 5.0) -> bool:
        """Terminate the running instance and take over the lock.

        Args:
            timeout: Seconds to wait for the other instance to die.

        Returns:
            True if the other instance is gone and this process acquired the lock.
        """
        if self._request(b"quit") == b"quitting":
            # Let the recorder finalize accepted saves and the editor finish an export.
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self.acquire():
                    return True
                time.sleep(0.1)
            return False
        pid: Optional[int] = self._otherPid()
        if pid is None or pid == os.getpid():
            return self.acquire()
        self._signal(pid, signal.SIGTERM)
        deadline: float = time.monotonic() + timeout
        killed: bool = False
        while time.monotonic() < deadline:
            if self.acquire():
                return True
            if not killed and time.monotonic() > deadline - timeout / 2:
                self._signal(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
                killed = True
            time.sleep(0.1)
        return False

    def _listen(self) -> bool:
        """Start listening and record our pid. Returns True on success."""
        if not self._server.listen(self._name):
            return False
        try:
            self._pidFile.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
        return True

    def _request(self, command: bytes, timeout: int = 1000) -> Optional[bytes]:
        """Send a command to the running instance.

        Args:
            command: ``ping``, ``pid`` or ``open``.
            timeout: Milliseconds to wait per step.

        Returns:
            The reply (empty if none came), or None if nothing could be reached.
        """
        sock: QLocalSocket = QLocalSocket()
        sock.connectToServer(self._name)
        if not sock.waitForConnected(timeout):
            return None
        sock.write(command + b"\n")
        sock.waitForBytesWritten(timeout)
        reply: bytes = b""
        if command != b"open" and sock.waitForReadyRead(timeout):
            reply = bytes(sock.readAll()).strip()
        sock.disconnectFromServer()
        return reply

    def _otherPid(self) -> Optional[int]:
        """Return the other instance's pid, asking it first, then the pid file."""
        reply: Optional[bytes] = self._request(b"pid")
        if reply and reply.isdigit():
            return int(reply)
        try:
            pid: int = int(self._pidFile.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None
        ok, owner, _host, _app = self._lock.getLockInfo()
        return pid if ok and owner == pid else None

    @staticmethod
    def _signal(pid: int, sig: int) -> None:
        """Send ``sig`` to ``pid``, ignoring a process that is already gone."""
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            pass

    def _onConnection(self) -> None:
        """Accept a client and handle its command once a full line arrives."""
        while self._server.hasPendingConnections():
            sock: QLocalSocket = self._server.nextPendingConnection()
            sock.readyRead.connect(lambda s=sock: self._handle(s))
            sock.disconnected.connect(sock.deleteLater)
            self._handle(sock)

    def _handle(self, sock: QLocalSocket) -> None:
        """Answer one client command."""
        if not sock.canReadLine():
            return
        command: bytes = bytes(sock.readLine()).strip()
        if command == b"open":
            self.openRequested.emit()
        elif command == b"quit":
            sock.write(b"quitting")
            sock.flush()
            self.quitRequested.emit()
        elif command == b"pid":
            sock.write(str(os.getpid()).encode())
        elif command == b"ping":
            sock.write(b"pong")
        sock.flush()
        sock.disconnectFromServer()
