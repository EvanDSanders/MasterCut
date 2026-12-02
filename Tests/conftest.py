"""Shared pytest setup: sandboxed environment, config isolation, Qt teardown, markers and media fixtures."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

# The environment is redirected before ``src`` is imported: ``DEFAULT_STORAGE_ROOT`` reads ``Path.home()`` at import time.
_REAL_XAUTHORITY: Path = Path.home() / ".Xauthority"
if "XAUTHORITY" not in os.environ and _REAL_XAUTHORITY.is_file():
    os.environ["XAUTHORITY"] = str(_REAL_XAUTHORITY)

SESSION_HOME: Path = Path(tempfile.mkdtemp(prefix="mastercut-tests-"))
for _variable, _sub in (
    ("HOME", ""),
    ("USERPROFILE", ""),
    ("XDG_CONFIG_HOME", ".config"),
    ("XDG_STATE_HOME", ".local/state"),
    ("XDG_DATA_HOME", ".local/share"),
    ("XDG_CACHE_HOME", ".cache"),
    ("XDG_RUNTIME_DIR", "run"),
    ("APPDATA", "AppData/Roaming"),
    ("LOCALAPPDATA", "AppData/Local"),
):
    _path: Path = SESSION_HOME / _sub if _sub else SESSION_HOME
    _path.mkdir(parents=True, exist_ok=True)
    os.environ[_variable] = str(_path)
os.chmod(SESSION_HOME / "run", 0o700)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("MASTERCUT_NO_SHM", None)

import pytest  # noqa: E402

LAYER_MARKERS: dict[str, tuple[str, ...]] = {
    "unit": ("unit",),
    "qt": ("qt",),
    "integration": ("integration", "ffmpeg"),
    "x11": ("x11",),
    "xvfb": ("xvfb",),
    "windows": ("windows",),
    "slow": ("slow", "timing"),
}
"""Folder under ``Tests/`` -> markers added to every test in it."""


def pytest_sessionfinish(session, exitstatus) -> None:
    """Remove the sandbox home."""
    shutil.rmtree(SESSION_HOME, ignore_errors=True)


def _x11Available() -> bool:
    if not os.environ.get("DISPLAY"):
        return False
    try:
        from Xlib import display

        display.Display().close()
    except Exception:  # noqa: BLE001 - any failure means no usable X server
        return False
    return True


_X11: bool = _x11Available()
_FFMPEG: bool = shutil.which("ffmpeg") is not None


def pytest_collection_modifyitems(config, items) -> None:
    """Add layer markers by folder and skip tests whose host requirement is missing."""
    skipX11 = pytest.mark.skip(reason="needs an X server (DISPLAY)")
    skipFfmpeg = pytest.mark.skip(reason="needs the ffmpeg binary")
    for item in items:
        parts: tuple[str, ...] = Path(str(item.fspath)).parts
        for folder, markers in LAYER_MARKERS.items():
            if folder in parts[parts.index("Tests") + 1 :][:1]:
                for marker in markers:
                    item.add_marker(getattr(pytest.mark, marker))
        if "x11" in item.keywords and not _X11:
            item.add_marker(skipX11)
        if "posix" in item.keywords and sys.platform == "win32":
            item.add_marker(pytest.mark.skip(reason="POSIX only (pipes, signals, shell scripts or python-xlib)"))
        if "ffmpeg" in item.keywords and not _FFMPEG:
            item.add_marker(skipFfmpeg)


@pytest.fixture(scope="session", autouse=True)
def _application():
    """One ``QApplication`` for the whole run, so core-only and widget tests can share it."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Give each test fresh settings that point into ``tmp_path`` and restore ``CONFIG`` afterwards.

    Yields a dict holding the real ``getConfigPath`` under that name, for the tests of the function itself.
    """
    from src.Configuration.Config import Config, ReadWrite
    from src.Configuration.DataTypes.RecordingSettings import RecordingSettings

    original: dict = dict(Config.CONFIG)
    Config.CONFIG.update(
        version=Config.CONFIG_VERSION,
        windows=[],
        audio=[],
        settings=RecordingSettings(storage_root=tmp_path / "Videos"),
    )
    originals: dict = {"getConfigPath": ReadWrite.getConfigPath}
    monkeypatch.setattr(ReadWrite, "getConfigPath", lambda: tmp_path / "settings.json")
    for variable, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming")):
        monkeypatch.setenv(variable, str(tmp_path / sub))
    theme = sys.modules.get("src.UI.Common.Theme")
    if theme is not None:
        theme._applied = None
        theme._bake.cache_clear()
    yield originals
    Config.CONFIG.clear()
    Config.CONFIG.update(original)


_HELD: list = []
_SHOTS: list = []


def _trackedTimer():
    """A QTimer whose ``singleShot`` can be cancelled at teardown, so a 4 s status reset from one test never fires in a later one."""
    from PySide6.QtCore import QTimer

    class Tracked(QTimer):
        @staticmethod
        def singleShot(msec, receiver, *rest):  # noqa: N802 - mirrors Qt
            timer = QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(receiver)
            timer.start(int(msec))
            _SHOTS.append(timer)

    return Tracked


@pytest.fixture(autouse=True)
def cancellable_single_shots(monkeypatch):
    """Make ``QTimer.singleShot`` in the app code cancellable, and cancel what is left after each test."""
    tracked = _trackedTimer()
    for name in ("src.UI.MainWindow", "src.Recorder.RecordingService"):
        monkeypatch.setattr(f"{name}.QTimer", tracked)
    yield
    for timer in _SHOTS:
        timer.stop()
    _SHOTS.clear()


@pytest.fixture
def hold():
    """Return ``hold(widget)``, which keeps a widget alive until the test's teardown.

    A ``MainWindow`` that is garbage collected while its logo animation thread runs aborts the interpreter, so a test
    must not let the last reference go when the test function returns.
    """

    def keep(widget):
        _HELD.append(widget)
        return widget

    return keep


@pytest.fixture(autouse=True)
def qt_teardown(_application):
    """Stop animation threads and close every window a test left open (a live renderer aborts the interpreter)."""
    yield
    app = _application
    logo = sys.modules.get("src.UI.AnimatedLogo")
    if logo is not None:
        for widget in app.allWidgets():
            if isinstance(widget, logo.AnimatedLogo):
                widget._renderer.stop()
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    _HELD.clear()
    app.setStyleSheet("")
    from PySide6.QtCore import QCoreApplication, QEvent

    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)


@pytest.fixture
def settings_factory(tmp_path):
    """Return a function that builds ``RecordingSettings`` rooted in ``tmp_path`` (override any field)."""
    from src.Configuration.DataTypes.RecordingSettings import RecordingSettings

    def make(**fields) -> RecordingSettings:
        fields.setdefault("storage_root", tmp_path / "Videos")
        return RecordingSettings(**fields)

    return make


@pytest.fixture
def chunk_dir(tmp_path):
    """Return a function that creates empty buffer chunk files: ``make(session_ms, count, directory=None)``."""

    def make(session: int, count: int, directory: Path | None = None) -> Path:
        folder: Path = directory or tmp_path / "Buffer"
        folder.mkdir(parents=True, exist_ok=True)
        for index in range(count):
            (folder / f"buf_{session}_{index:06d}.mkv").write_bytes(b"x")
        return folder

    return make


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    """A one-second MKV with a video stream and two audio streams titled ``Game`` and ``Mic``."""
    from Tests.support.media import makeVideo

    return makeVideo(tmp_path_factory.mktemp("media") / "sample.mkv")


PACTL_SCRIPT = """#!{python}
import os, sys
arguments = [a for a in sys.argv[1:] if not a.startswith("--format")]
name = "_".join(arguments)
folder = os.environ["FAKE_PACTL_DIR"]
for extension in ("json", "txt"):
    path = os.path.join(folder, name + "." + extension)
    if os.path.exists(path):
        sys.stdout.write(open(path).read())
        sys.exit(0)
sys.exit(1)
"""


@pytest.fixture
def fake_pactl(tmp_path, monkeypatch):
    """Put a stand-in ``pactl`` first on ``PATH``. Returns ``put(name, content)``.

    ``name`` is the arguments joined with ``_`` (``list_sources``, ``list_sink-inputs``, ``get-default-sink``);
    a ``str`` content is written as text, anything else as JSON. A command without a file exits with status 1.
    """
    import json

    folder = tmp_path / "fakepactl"
    folder.mkdir()
    script = folder / "pactl"
    script.write_text(PACTL_SCRIPT.format(python=sys.executable))
    script.chmod(0o755)
    data = tmp_path / "pactl-data"
    data.mkdir()
    monkeypatch.setenv("FAKE_PACTL_DIR", str(data))
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    def put(name: str, content) -> None:
        if isinstance(content, str):
            (data / f"{name}.txt").write_text(content)
        else:
            (data / f"{name}.json").write_text(json.dumps(content))

    return put
