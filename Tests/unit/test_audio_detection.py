"""Audio rule matching and application stream lookup, driven through a fake backend."""

import pytest

from Tests.support.fakes import FakeAudioDetection
from src.BackgroundDetection.AudioDetection import AudioInfo, AudioStream
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput

MIC = AudioInfo("alsa_input.yeti", "Yeti Microphone", "In")
SPEAKERS = AudioInfo("alsa_output.pci.monitor", "Monitor of Speakers", "Out")
HEADSET = AudioInfo("alsa_output.usb.monitor", "Monitor of Headset", "Out")


def _detector(*devices: AudioInfo) -> FakeAudioDetection:
    detection = FakeAudioDetection()
    detection.fake_devices = list(devices)
    return detection


def test_info_label() -> None:
    assert MIC.label == "[In] Yeti Microphone"
    assert AudioInfo("node.x", "", "Out").label == "[Out] node.x"


def test_rules_match_present_devices_of_their_own_kind() -> None:
    detection = _detector(MIC, SPEAKERS)
    mic = AudioInput(match_type="substring", pattern="yeti", name="Mic")
    desktop = AudioOutput(match_type="glob", pattern="*.monitor", name="Desktop")
    wrongKind = AudioOutput(match_type="substring", pattern="yeti", name="Not a monitor")
    absent = AudioInput(match_type="class", pattern="nothing", name="Absent")
    detection.setRules([mic, desktop, wrongKind, absent])
    assert detection.detectedRules == [mic, desktop]
    assert detection.deviceFor(mic) == MIC and detection.deviceFor(desktop) == SPEAKERS
    assert detection.deviceFor(wrongKind) is None and detection.deviceFor(absent) is None


def test_the_first_matching_device_is_used() -> None:
    rule = AudioOutput(match_type="glob", pattern="*.monitor", name="Any")
    detection = _detector(SPEAKERS, HEADSET)
    detection.refresh()
    assert detection.match(rule) == SPEAKERS


def test_device_for_uses_identity_not_equality() -> None:
    detection = _detector(MIC)
    one = AudioInput(match_type="class", pattern="alsa_input.yeti", name="Mic")
    twin = AudioInput(match_type="class", pattern="alsa_input.yeti", name="Mic")
    detection.setRules([one])
    assert detection.deviceFor(one) == MIC and detection.deviceFor(twin) is None


def test_devices_changed_fires_only_on_a_change_but_refreshed_always() -> None:
    detection = _detector(MIC)
    rule = AudioInput(match_type="substring", pattern="yeti", name="Mic")
    changed, refreshed = [], []
    detection.devicesChanged.connect(lambda: changed.append(1))
    detection.refreshed.connect(lambda: refreshed.append(1))
    detection.setRules([rule])
    assert (len(changed), len(refreshed)) == (1, 1)
    detection.refresh()
    assert (len(changed), len(refreshed)) == (1, 2)
    detection.fake_devices = []
    detection.refresh()
    assert (len(changed), len(refreshed)) == (2, 3)
    assert detection.detectedRules == []


def test_a_new_device_without_rules_still_counts_as_a_change() -> None:
    detection = _detector()
    changed = []
    detection.devicesChanged.connect(lambda: changed.append(1))
    detection.refresh()
    assert changed == []
    detection.fake_devices = [MIC]
    detection.refresh()
    assert changed == [1] and detection.devices == [MIC]


def test_lists_are_copies_and_the_default_output_is_kept() -> None:
    detection = _detector(SPEAKERS)
    detection.fake_streams = [AudioStream(1, "App")]
    detection.fake_default = SPEAKERS
    detection.refresh()
    detection.devices.clear()
    detection.streams.clear()
    assert detection.devices == [SPEAKERS] and len(detection.streams) == 1
    assert detection.defaultOutput == SPEAKERS


def test_interval_has_a_one_second_floor() -> None:
    detection = FakeAudioDetection()
    detection.setInterval(7)
    assert detection._timer.interval() == 7000
    detection.setInterval(0)
    assert detection._timer.interval() == 1000


def test_start_scans_once_and_is_idempotent_and_stop_stops_the_timer() -> None:
    detection = _detector(MIC)
    scans = []
    detection.refreshed.connect(lambda: scans.append(1))
    detection.start()
    detection.start()
    assert detection._timer.isActive() and len(scans) == 2
    detection.stop()
    assert not detection._timer.isActive()


WINDOW = WindowInfo(1, "Game", "Game", "game", 10)


@pytest.mark.parametrize(
    ("streams", "expected"),
    [
        ([AudioStream(1, "x", "other", 99), AudioStream(2, "x", "game", 5), AudioStream(3, "Game", "", 0)], 2),
        ([AudioStream(1, "x", "game", 5), AudioStream(2, "x", "other", 10)], 2),
        ([AudioStream(1, "x", "", 10, corked=True), AudioStream(2, "x", "", 10)], 2),
        ([AudioStream(1, "x", "", 10, corked=True)], 1),
        ([AudioStream(1, "x", "GAME", 5)], 1),
        ([AudioStream(1, "game", "other", 5)], 1),
        ([AudioStream(1, "x", "other", 5)], None),
        ([], None),
    ],
)
def test_stream_lookup_prefers_pid_then_executable_then_class(streams, expected) -> None:
    detection = FakeAudioDetection()
    detection.fake_streams = streams
    detection.refresh()
    found = detection.streamFor(WINDOW)
    assert (found.id if found else None) == expected


def test_stream_lookup_without_a_window_or_identity() -> None:
    detection = FakeAudioDetection()
    detection.fake_streams = [AudioStream(1, "", "", 0)]
    detection.refresh()
    assert detection.streamFor(None) is None
    assert detection.streamFor(WindowInfo(5)) is None
