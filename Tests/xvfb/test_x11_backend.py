"""X11 detection and capture against a private Xvfb with synthetic EWMH properties (no window manager)."""

import os
import shutil
import subprocess
import time

import pytest
from PySide6.QtCore import QCoreApplication
from Xlib import X, Xatom, display

from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.DataTypes.Window import Window
from src.Platforms.LinuxX11.Detection import X11Detection
from src.Platforms.LinuxX11.WindowProvider import X11DesktopSource, X11WindowProvider, X11WindowSource
from src.Recorder.WindowProvider import DisplayInfo

pytestmark = pytest.mark.skipif(shutil.which("Xvfb") is None, reason="needs the Xvfb binary")

SIZE = (800, 600)


@pytest.fixture(scope="session")
def server():
    """A private X server; the user's desktop is never touched."""
    read, write = os.pipe()
    process = subprocess.Popen(
        ["Xvfb", "-displayfd", str(write), "-screen", "0", f"{SIZE[0]}x{SIZE[1]}x24", "+extension", "Composite", "-nolisten", "tcp"],
        pass_fds=(write,), stderr=subprocess.DEVNULL,
    )
    os.close(write)
    number = b""
    deadline = time.monotonic() + 20
    while not number.endswith(b"\n") and time.monotonic() < deadline:
        number += os.read(read, 16)
    os.close(read)
    if not number.strip():
        process.kill()
        pytest.skip("Xvfb did not start")
    yield f":{number.strip().decode()}"
    process.kill()
    process.wait(10)


class Desk:
    """Helpers that act as window manager and applications on the private server."""

    def __init__(self, name: str) -> None:
        self.display = display.Display(name)
        self.root = self.display.screen().root
        self.windows: list = []

    def window(self, title: str = "", wm_class: tuple[str, str] | None = ("inst", "Klass"), pid: int | None = None, color: int = 0x123456, size=(64, 32)):
        win = self.root.create_window(
            0, 0, size[0], size[1], 0, self.display.screen().root_depth, X.InputOutput, X.CopyFromParent,
            override_redirect=True, background_pixel=color,
        )
        if title:
            win.change_property(self.atom("_NET_WM_NAME"), self.atom("UTF8_STRING"), 8, title.encode())
        if wm_class:
            win.set_wm_class(*wm_class)
        if pid is not None:
            win.change_property(self.atom("_NET_WM_PID"), Xatom.CARDINAL, 32, [pid])
        win.map()
        self.display.sync()
        self.windows.append(win)
        return win

    def atom(self, name: str) -> int:
        return self.display.intern_atom(name)

    def clients(self, *windows, stacking: bool = True) -> None:
        name = "_NET_CLIENT_LIST_STACKING" if stacking else "_NET_CLIENT_LIST"
        self.root.change_property(self.atom(name), Xatom.WINDOW, 32, [w if isinstance(w, int) else w.id for w in windows])
        self.display.sync()

    def active(self, window) -> None:
        self.root.change_property(self.atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW, 32, [0 if window is None else window.id])
        self.display.sync()

    def close(self) -> None:
        for name in ("_NET_CLIENT_LIST_STACKING", "_NET_CLIENT_LIST", "_NET_ACTIVE_WINDOW"):
            self.root.delete_property(self.atom(name))
        for win in self.windows:
            try:
                win.destroy()
            except Exception:  # noqa: BLE001 - already gone
                pass
        self.display.sync()
        self.display.close()


@pytest.fixture
def desk(server, monkeypatch):
    monkeypatch.setenv("DISPLAY", server)
    helper = Desk(server)
    yield helper
    helper.close()


def test_the_window_list_reads_title_class_pid_and_executable(desk: Desk) -> None:
    first = desk.window("First window", ("one", "ClassOne"), pid=os.getpid())
    second = desk.window("Zweites Fenster ä", ("two", "ClassTwo"))
    desk.clients(first, second)
    one, two = X11Detection().listWindows()
    assert (one.id, one.title, one.wm_class, one.pid) == (first.id, "First window", "ClassOne", os.getpid())
    assert one.executable == os.path.basename(os.readlink(f"/proc/{os.getpid()}/exe"))
    assert (two.id, two.title, two.wm_class, two.pid, two.executable) == (second.id, "Zweites Fenster ä", "ClassTwo", 0, "")


def test_the_unstacked_client_list_is_the_fallback(desk: Desk) -> None:
    win = desk.window("Only in the plain list")
    desk.clients(win, stacking=False)
    assert [w.title for w in X11Detection().listWindows()] == ["Only in the plain list"]


def test_without_any_list_there_are_no_windows(desk: Desk) -> None:
    assert X11Detection().listWindows() == []


def test_windows_that_vanished_are_skipped(desk: Desk) -> None:
    alive, gone = desk.window("alive"), desk.window("gone")
    desk.clients(alive, 0x7FFFFFF1, gone)
    gone.destroy()
    desk.display.sync()
    assert [w.title for w in X11Detection().listWindows()] == ["alive"]


def test_the_legacy_name_is_used_and_a_malformed_class_is_ignored(desk: Desk) -> None:
    win = desk.window(wm_class=None)
    win.change_property(Xatom.WM_NAME, Xatom.STRING, 8, "Legacy ä".encode("latin-1"))
    win.change_property(Xatom.WM_CLASS, Xatom.STRING, 8, b"onlyone\x00")
    desk.display.sync()
    desk.clients(win)
    (info,) = X11Detection().listWindows()
    assert info.title == "Legacy ä" and info.wm_class == ""  # python-xlib returns None for a class without two strings


def test_a_window_with_nothing_has_empty_fields(desk: Desk) -> None:
    win = desk.window(wm_class=None)
    desk.clients(win)
    (info,) = X11Detection().listWindows()
    assert (info.title, info.wm_class, info.pid, info.executable) == ("", "", 0, "")


def test_the_focused_window_comes_from_the_active_window_property(desk: Desk) -> None:
    win = desk.window("Focused", ("f", "FocusClass"))
    detection = X11Detection()
    assert detection.queryFocusedWindow() is None
    desk.active(win)
    assert detection.queryFocusedWindow().wm_class == "FocusClass"
    desk.active(None)
    assert detection.queryFocusedWindow() is None


def test_a_focus_change_event_reaches_the_rules_through_qt(desk: Desk, qtbot) -> None:
    game, other = desk.window("Space Game", ("space", "SpaceGame")), desk.window("Notes", ("notes", "Notes"))
    desk.clients(other, game)
    detection = X11Detection([Window(match_type="class", pattern="spacegame", name="Game")])
    entered, left = [], []
    detection.windowFocused.connect(lambda rule, info: entered.append(info.title))
    detection.windowUnfocused.connect(lambda rule: left.append(rule.name))
    detection.start()
    try:
        assert detection.isHooked and detection.recordedWindow.title == "Space Game"
        with qtbot.waitSignal(detection.windowFocused, timeout=3000):
            desk.active(game)
        with qtbot.waitSignal(detection.windowUnfocused, timeout=3000):
            desk.active(other)
        assert entered == ["Space Game"] and left == ["Game"]
    finally:
        detection.stop()
    assert not detection.isHooked and detection._display is None


def test_a_title_change_of_the_focused_window_is_noticed(desk: Desk, qtbot) -> None:
    win = desk.window("Before", ("t", "Titled"))
    desk.clients(win)
    desk.active(win)
    detection = X11Detection([Window(match_type="class", pattern="titled", name="T")])
    titles = []
    detection.focusChanged.connect(lambda info: titles.append(info.title if info else None))
    detection.start()
    try:
        with qtbot.waitSignal(detection.focusChanged, timeout=3000):
            win.change_property(desk.atom("_NET_WM_NAME"), desk.atom("UTF8_STRING"), 8, b"After")
            desk.display.sync()
        assert titles[-1] == "After"
    finally:
        detection.stop()


def test_stopping_twice_and_listing_after_stop_work(desk: Desk) -> None:
    detection = X11Detection()
    detection.start()
    detection.stop()
    detection.stop()
    assert detection.listWindows() == [] and detection.queryFocusedWindow() is None


def test_the_provider_lists_pickable_windows_topmost_first_and_skips_nameless_ones(desk: Desk) -> None:
    bottom, top, nameless = desk.window("Bottom", ("b", "B")), desk.window("Top", ("t", "T")), desk.window(wm_class=None)
    desk.clients(bottom, nameless, top)
    assert [w.title for w in X11WindowProvider().listWindows()] == ["Top", "Bottom"]


def test_the_provider_lists_the_display_and_makes_sources(desk: Desk) -> None:
    provider = X11WindowProvider()
    (shown,) = provider.listDisplays()[:1]
    assert (shown.width, shown.height) == SIZE
    assert isinstance(provider.createWindowSource(WindowInfo(1)), X11WindowSource)
    assert isinstance(provider.createDesktopSource(), X11DesktopSource)
    fixed = provider.createDisplaySource(shown)
    assert isinstance(fixed, X11DesktopSource) and fixed._fixed == shown


def _pixel(frame) -> bytes:
    return frame.data[:3]


def test_a_window_is_captured_with_its_own_pixels(desk: Desk) -> None:
    win = desk.window("Capture me", color=0x123456, size=(64, 32))
    desk.display.sync()
    source = X11WindowSource(WindowInfo(win.id, "Capture me"))
    assert source.label == "Capture me" and source.grab() is None
    source.open()
    try:
        frame = source.grab()
        assert (frame.width, frame.height, len(frame.data)) == (64, 32, 64 * 32 * 4) and _pixel(frame) == bytes([0x56, 0x34, 0x12])
        win.configure(width=96, height=48)
        desk.display.sync()
        resized = source.grab()
        assert (resized.width, resized.height) == (96, 48)
        win.unmap()
        desk.display.sync()
        assert source.grab() is None
    finally:
        source.close()
    source.close()
    assert source.grab() is None


def test_the_window_source_falls_back_to_the_title_then_the_class() -> None:
    assert X11WindowSource(WindowInfo(1, "", "Klass")).label == "Klass"


def test_the_desktop_is_captured_whole(desk: Desk) -> None:
    desk.root.warp_pointer(10, 10)
    desk.display.sync()
    source = X11DesktopSource()
    assert source.label == "Desktop" and source.grab() is None
    source.open()
    try:
        frame = source.grab()
        assert (frame.width, frame.height) == SIZE and len(frame.data) == SIZE[0] * SIZE[1] * 4
        assert source.label.startswith("Desktop (")
        for _ in range(7):
            assert source.grab() is not None
    finally:
        source.close()
    assert source.grab() is None


def test_a_fixed_display_is_followed_by_name(desk: Desk) -> None:
    name = X11WindowProvider().listDisplays()[0].name
    source = X11DesktopSource(DisplayInfo(name, *SIZE))
    source.open()
    try:
        assert source.label == f"Display {name}" and (source.grab().width, source.grab().height) == SIZE
    finally:
        source.close()


def test_the_event_loop_keeps_running_after_detection_stops(desk: Desk, qtbot) -> None:
    detection = X11Detection()
    detection.start()
    detection.stop()
    QCoreApplication.processEvents()
