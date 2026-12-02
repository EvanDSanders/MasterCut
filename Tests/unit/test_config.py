"""The in-place global configuration store."""

from src.Configuration.Config import Config
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.RecordingSettings import RecordingSettings
from src.Configuration.DataTypes.Window import Window


def _window(name: str = "A", enabled: bool = True) -> Window:
    return Window(match_type="class", pattern="x", name=name, enabled=enabled)


def test_fresh_config_is_empty() -> None:
    assert Config.getWindows() == []
    assert Config.getAudioDevices() == []
    assert isinstance(Config.getSettings(), RecordingSettings)


def test_getters_return_live_lists() -> None:
    assert Config.getWindows() is Config.CONFIG["windows"]
    assert Config.getAudioDevices() is Config.CONFIG["audio"]
    assert Config.getSettings() is Config.CONFIG["settings"]


def test_add_and_enabled_filter_keep_order() -> None:
    first, off, last = _window("first"), _window("off", enabled=False), _window("last")
    for rule in (first, off, last):
        Config.addWindow(rule)
    assert Config.getWindows() == [first, off, last]
    assert [w.name for w in Config.getEnabledWindows()] == ["first", "last"]


def test_remove_window_is_by_identity() -> None:
    one, twin = _window(), _window()
    assert one == twin and one is not twin
    Config.addWindow(one)
    Config.addWindow(twin)
    assert Config.removeWindow(twin) is True
    assert len(Config.getWindows()) == 1 and Config.getWindows()[0] is one
    assert Config.removeWindow(twin) is False
    assert Config.removeWindow(_window()) is False


def test_audio_rules_keep_track_order_and_filter_enabled() -> None:
    mic = AudioInput(match_type="class", pattern="mic", name="Mic")
    desk = AudioOutput(match_type="class", pattern="d.monitor", name="Desktop", enabled=False)
    game = AudioOutput(match_type="class", pattern="g.monitor", name="Game")
    for rule in (mic, desk, game):
        Config.addAudioDevice(rule)
    assert Config.getAudioDevices() == [mic, desk, game]
    assert Config.getEnabledAudioDevices() == [mic, game]


def test_remove_audio_device_is_by_identity() -> None:
    one = AudioInput(match_type="class", pattern="mic", name="Mic")
    twin = AudioInput(match_type="class", pattern="mic", name="Mic")
    Config.addAudioDevice(one)
    Config.addAudioDevice(twin)
    assert Config.removeAudioDevice(twin) is True
    assert Config.getAudioDevices()[0] is one and len(Config.getAudioDevices()) == 1
    assert Config.removeAudioDevice(twin) is False


def test_version_constant_is_stored() -> None:
    assert Config.CONFIG["version"] == Config.CONFIG_VERSION
