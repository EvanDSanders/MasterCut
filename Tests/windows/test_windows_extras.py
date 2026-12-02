"""More of the Windows backend through stand-ins for ctypes, soundcard, winaudio and mss (runs on any OS)."""

import ctypes
import runpy
import sys
import types
from unittest.mock import MagicMock

import numpy as np
import pytest

from src.BackgroundDetection.AudioDetection import AudioInfo, AudioStream
from src.BackgroundDetection.Detection import WindowInfo
from src.Platforms.Windows import AudioInput as audioInput
from src.Platforms.Windows import WindowProvider as module
from src.Platforms.Windows.AudioDetection import WindowsAudioDetection
from src.Recorder.WindowProvider import DisplayInfo


class Stop(Exception):
    """Ends a capture loop that would otherwise never finish."""


def _modules(monkeypatch, **fakes) -> None:
    for name, fake in fakes.items():
        monkeypatch.setitem(sys.modules, name, fake)


def _device(identifier: str, name: str, loopback: bool):
    return types.SimpleNamespace(id=identifier, name=name, isloopback=loopback)


def test_endpoints_become_inputs_and_output_loopbacks(monkeypatch) -> None:
    soundcard = types.SimpleNamespace(all_microphones=lambda include_loopback: [_device("m1", "Mic", False), _device("s1", "Speakers", True)])
    _modules(monkeypatch, soundcard=soundcard)
    assert WindowsAudioDetection().listDevices() == [AudioInfo("m1", "Mic", "In"), AudioInfo("s1", "Speakers", "Out")]


def test_endpoint_enumeration_failures_mean_no_devices(monkeypatch) -> None:
    def broken(include_loopback):
        raise RuntimeError("no audio service")

    _modules(monkeypatch, soundcard=types.SimpleNamespace(all_microphones=broken))
    assert WindowsAudioDetection().listDevices() == []


def test_sessions_become_streams_and_idle_ones_are_corked(monkeypatch) -> None:
    sessions = [
        types.SimpleNamespace(pid=10, name="game.exe", state=1),
        types.SimpleNamespace(pid=11, name="music.exe", state=0),
        types.SimpleNamespace(pid=0, name="system", state=1),
    ]
    _modules(monkeypatch, winaudio=types.SimpleNamespace(list_sessions=lambda: sessions))
    assert WindowsAudioDetection().listStreams() == [
        AudioStream(10, "game.exe", "game.exe", 10, False), AudioStream(11, "music.exe", "music.exe", 11, True),
    ]


def test_session_enumeration_failures_mean_no_streams(monkeypatch) -> None:
    def broken():
        raise OSError("denied")

    _modules(monkeypatch, winaudio=types.SimpleNamespace(list_sessions=broken))
    assert WindowsAudioDetection().listStreams() == []


def test_default_output_is_the_loopback_of_the_default_speaker(monkeypatch) -> None:
    devices = [AudioInfo("m1", "Mic", "In"), AudioInfo("s1", "Speakers", "Out"), AudioInfo("s2", "Headset", "Out")]
    detection = WindowsAudioDetection()
    _modules(monkeypatch, soundcard=types.SimpleNamespace(default_speaker=lambda: types.SimpleNamespace(id="s2")))
    assert detection.queryDefaultOutput(devices) == devices[2]
    _modules(monkeypatch, soundcard=types.SimpleNamespace(default_speaker=lambda: None))
    assert detection.queryDefaultOutput(devices) is None

    def broken():
        raise RuntimeError("no speaker")

    _modules(monkeypatch, soundcard=types.SimpleNamespace(default_speaker=broken))
    assert detection.queryDefaultOutput(devices) is None


def test_stream_lookup_needs_a_pid_and_an_executable() -> None:
    detection = WindowsAudioDetection()
    detection._streams = [AudioStream(5, "app", "app.exe", 5)]
    assert detection.streamFor(None) is None
    assert detection.streamFor(WindowInfo(1, executable="app.exe", pid=0)) is None
    assert detection.streamFor(WindowInfo(1, executable="", pid=5)) is None
    assert detection.streamFor(WindowInfo(1, executable="app.exe", pid=5)).id == 5


def test_sources_run_the_helper_module_with_the_right_arguments() -> None:
    detection = WindowsAudioDetection()
    device = detection.deviceSource(AudioInfo("s1", "Speakers", "Out"))
    assert device.label == "[Out] Speakers" and device.command[1:] == ("-m", "src.Platforms.Windows.AudioInput", "endpoint", "Out", "s1")
    stream = detection.streamSource(AudioStream(7, "x", "game.exe", 7))
    assert stream.label == "game.exe" and stream.command[1:] == ("-m", "src.Platforms.Windows.AudioInput", "process", "7", "game.exe")


class _Sink:
    def __init__(self) -> None:
        self.data, self.flushes = [], 0

    def write(self, data: bytes) -> None:
        self.data.append(bytes(data))

    def flush(self) -> None:
        self.flushes += 1


def test_process_audio_forwards_packets_until_the_capture_ends(monkeypatch) -> None:
    packets = iter([b"abc", None, b"def"])

    def read_frame(timeout_ms):
        try:
            return next(packets)
        except StopIteration:
            raise Stop

    capture = MagicMock(target_pid=42, read_frame=read_frame)
    capture.__enter__.return_value = capture
    _modules(monkeypatch, winaudio=types.SimpleNamespace(Capture=MagicMock(return_value=capture)))
    sink = _Sink()
    with pytest.raises(Stop):
        audioInput.processAudio(42, "game.exe", sink)
    assert sink.data == [b"abc", b"def"] and sink.flushes == 2


def _endpoint(blocks, identifier: str = "s1", loopback: bool = True):
    queue = iter(blocks)

    def record(numframes):
        try:
            return next(queue)
        except StopIteration:
            raise Stop

    recorder = MagicMock(record=record)
    recorder.__enter__.return_value = recorder
    return types.SimpleNamespace(id=identifier, isloopback=loopback, recorder=lambda samplerate, blocksize: recorder)


def test_endpoint_audio_converts_floats_to_stereo_int16(monkeypatch) -> None:
    stereo = np.full((4, 2), 0.5, dtype=np.float32)
    mono = np.full((4, 1), -1.5, dtype=np.float32)
    _modules(monkeypatch, soundcard=types.SimpleNamespace(all_microphones=lambda include_loopback: [_endpoint([stereo, mono])]))
    sink = _Sink()
    with pytest.raises(Stop):
        audioInput.endpointAudio("Out", "s1", sink)
    first, second = (np.frombuffer(chunk, dtype="<i2").reshape(-1, 2) for chunk in sink.data)
    assert (first == 16383).all() and (second == -32767).all()


@pytest.mark.parametrize(("kind", "identifier"), [("Out", "other"), ("In", "s1")])
def test_a_missing_or_mismatched_endpoint_is_an_error(monkeypatch, kind, identifier) -> None:
    _modules(monkeypatch, soundcard=types.SimpleNamespace(all_microphones=lambda include_loopback: [_endpoint([], "s1", True)]))
    with pytest.raises(RuntimeError, match="disconnected"):
        audioInput.endpointAudio(kind, identifier, _Sink())


def test_the_helper_rejects_an_unknown_mode(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["AudioInput", "bogus", "a", "b"])
    monkeypatch.delitem(sys.modules, "src.Platforms.Windows.AudioInput", raising=False)
    with pytest.raises(SystemExit, match="Unknown Windows audio source"):
        runpy.run_module("src.Platforms.Windows.AudioInput", run_name="__main__")


def _lib(monkeypatch):
    library = MagicMock()
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: library, raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", lambda *a: (lambda function: function), raising=False)
    return library


def test_monitors_are_read_from_the_enumeration_callback(monkeypatch) -> None:
    library = _lib(monkeypatch)

    def fill(handle, reference):
        info = reference._obj
        left, top = (0, 0) if handle == 1 else (1920, 0)
        info.rect.left, info.rect.top, info.rect.right, info.rect.bottom = left, top, left + 1920, top + 1080
        info.device = f"DISPLAY{handle}"
        return True

    def enumerate_(dc, bounds, callback, data):
        for handle in (1, 2):
            callback(handle, None, None, 0)
        return True

    library.GetMonitorInfoW.side_effect = fill
    library.EnumDisplayMonitors.side_effect = enumerate_
    found = module.monitors()
    assert [(m.display.name, m.display.width, m.display.height, m.left) for m in found] == [("DISPLAY1", 1920, 1080, 0), ("DISPLAY2", 1920, 1080, 1920)]


def test_the_process_of_a_window(monkeypatch) -> None:
    library = _lib(monkeypatch)
    library.GetWindowThreadProcessId.side_effect = lambda hwnd, pid: setattr(pid._obj, "value", 321)
    assert module.processOf(99) == 321


def test_a_window_source_is_labelled_by_title_then_executable() -> None:
    assert module.WindowSource(WindowInfo(1, "Title", executable="x.exe")).label == "Title"
    assert module.WindowSource(WindowInfo(1, "", executable="x.exe")).label == "x.exe"


def _displays(monkeypatch):
    monkeypatch.setattr(
        module, "monitors",
        lambda: [module.Monitor(DisplayInfo("A", 100, 50), 0, 0), module.Monitor(DisplayInfo("B", 200, 80), 100, 0)],
    )


def _shot(width: int, height: int):
    return types.SimpleNamespace(width=width, height=height, bgra=bytes(width * height * 4))


def _screen_source(monkeypatch, fixed=None, cursor=(150, 10), cursor_ok=True):
    library = _lib(monkeypatch)

    def position(point):
        point._obj.x, point._obj.y = cursor
        return cursor_ok

    library.GetCursorPos.side_effect = position
    screen = MagicMock()
    screen.grab.side_effect = lambda box: _shot(box[2] - box[0], box[3] - box[1])
    _modules(monkeypatch, mss=types.SimpleNamespace(mss=lambda: screen))
    _displays(monkeypatch)
    source = module.DisplaySource(fixed)
    source.open()
    return source, screen


def test_the_display_under_the_pointer_is_captured(monkeypatch) -> None:
    source, screen = _screen_source(monkeypatch, cursor=(150, 10))
    frame = source.grab()
    assert (frame.width, frame.height) == (200, 80) and screen.grab.call_args.args[0] == (100, 0, 300, 80)
    assert source.label == "Display under pointer"


def test_a_pointer_outside_every_display_gives_no_frame(monkeypatch) -> None:
    source, _screen = _screen_source(monkeypatch, cursor=(5000, 5000))
    assert source.grab() is None


def test_an_unreadable_pointer_gives_no_frame(monkeypatch) -> None:
    source, _screen = _screen_source(monkeypatch, cursor_ok=False)
    assert source.grab() is None


def test_a_fixed_display_ignores_the_pointer(monkeypatch) -> None:
    source, screen = _screen_source(monkeypatch, fixed=DisplayInfo("A", 100, 50), cursor=(150, 10))
    frame = source.grab()
    assert (frame.width, frame.height) == (100, 50) and source.label == "A"
    missing, _ = _screen_source(monkeypatch, fixed=DisplayInfo("Gone", 1, 1))
    assert missing.grab() is None


def test_closing_a_display_source_closes_the_screen_once(monkeypatch) -> None:
    source, screen = _screen_source(monkeypatch)
    source.close()
    source.close()
    screen.close.assert_called_once()
    module.DisplaySource().close()


def test_the_provider_makes_sources_and_lists_things(monkeypatch) -> None:
    first, second = WindowInfo(1, "bottom"), WindowInfo(2, "top")
    monkeypatch.setattr(module, "WindowsDetection", lambda: types.SimpleNamespace(listWindows=lambda: [first, second]))
    _displays(monkeypatch)
    provider = module.WindowsWindowProvider()
    assert provider.listWindows() == [second, first]
    assert [d.name for d in provider.listDisplays()] == ["A", "B"]
    assert isinstance(provider.createWindowSource(first), module.WindowSource)
    assert provider.createDesktopSource().fixed is None
    assert provider.createDisplaySource(DisplayInfo("A", 1, 1)).fixed.name == "A"


def test_window_enumeration_lists_visible_titled_windows_bottom_first(monkeypatch) -> None:
    from src.Platforms.Windows.Detection import WindowsDetection

    library = _lib(monkeypatch)
    detection = WindowsDetection()
    library.IsWindowVisible.side_effect = lambda hwnd: hwnd != 2
    library.EnumWindows.side_effect = lambda callback, data: [callback(hwnd, 0) for hwnd in (1, 2, 3, 4)] and True
    monkeypatch.setattr(
        detection, "windowInfo", lambda hwnd: None if hwnd == 4 else WindowInfo(hwnd, "" if hwnd == 3 else f"window {hwnd}", pid=hwnd)
    )
    assert [w.id for w in detection.listWindows()] == [1]
    detection.windowInfo = lambda hwnd: WindowInfo(hwnd, f"window {hwnd}", pid=hwnd)
    assert [w.id for w in detection.listWindows()] == [4, 3, 1]
