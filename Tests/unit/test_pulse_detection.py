"""The PulseAudio / PipeWire backend, run against a fake ``pactl``."""

import subprocess

import pytest

from src.BackgroundDetection.AudioDetection import AudioInfo, AudioStream
from src.BackgroundDetection.Detection import WindowInfo
from src.Platforms.LinuxX11 import AudioDetection as module
from src.Platforms.LinuxX11.AudioDetection import PulseAudioDetection

pytestmark = pytest.mark.posix


SOURCES = [
    {"name": "alsa_input.usb-yeti", "description": "Yeti Microphone"},
    {"name": "alsa_output.pci.monitor", "description": "Monitor of Speakers"},
    {"description": "A source without a name"},
]
SINK_INPUTS = [
    {
        "index": 7,
        "corked": True,
        "properties": {"application.name": "Game", "application.process.id": "123", "application.process.binary": "/usr/bin/game"},
    },
    {"index": 8, "properties": {"application.process.id": "not-a-number"}},
    {"index": 9},
]


def test_sources_become_inputs_and_output_monitors(fake_pactl) -> None:
    fake_pactl("list_sources", SOURCES)
    assert PulseAudioDetection().listDevices() == [
        AudioInfo("alsa_input.usb-yeti", "Yeti Microphone", "In"),
        AudioInfo("alsa_output.pci.monitor", "Monitor of Speakers", "Out"),
    ]


def test_sink_inputs_become_streams(fake_pactl) -> None:
    fake_pactl("list_sink-inputs", SINK_INPUTS)
    assert PulseAudioDetection().listStreams() == [
        AudioStream(7, "Game", "game", 123, True),
        AudioStream(8, "", "", 0, False),
        AudioStream(9, "", "", 0, False),
    ]


def test_default_output_is_the_monitor_of_the_default_sink(fake_pactl) -> None:
    fake_pactl("list_sources", SOURCES)
    fake_pactl("get-default-sink", "alsa_output.pci\n")
    detection = PulseAudioDetection()
    assert detection.queryDefaultOutput(detection.listDevices()).node == "alsa_output.pci.monitor"


def test_default_output_is_none_when_nothing_matches(fake_pactl) -> None:
    fake_pactl("list_sources", SOURCES)
    detection = PulseAudioDetection()
    assert detection.queryDefaultOutput(detection.listDevices()) is None
    fake_pactl("get-default-sink", "something-else\n")
    assert detection.queryDefaultOutput(detection.listDevices()) is None


@pytest.mark.parametrize("content", ["not json", "{}", '"text"', ""])
def test_unusable_output_means_nothing_found(fake_pactl, content: str) -> None:
    fake_pactl("list_sources", content if content else " ")
    assert PulseAudioDetection().listDevices() == []


def test_a_missing_pactl_means_nothing_found(monkeypatch) -> None:
    monkeypatch.setenv("PATH", "/nonexistent")
    detection = PulseAudioDetection()
    assert detection.listDevices() == [] and detection.listStreams() == []
    assert detection.queryDefaultOutput([]) is None


def test_a_hung_pactl_is_given_up_on(monkeypatch) -> None:
    def hang(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("pactl", 3)

    monkeypatch.setattr(module.subprocess, "run", hang)
    detection = PulseAudioDetection()
    assert detection.listDevices() == [] and detection.queryDefaultOutput([]) is None


def test_device_source_records_the_named_source() -> None:
    source = PulseAudioDetection().deviceSource(AudioInfo("alsa_input.x", "Mic", "In"))
    assert source.label == "Mic"
    assert source.command == (
        "parec", "-d", "alsa_input.x", "--format=s16le", "--rate=48000", "--channels=2", "--latency-msec=20",
    )
    assert PulseAudioDetection().deviceSource(AudioInfo("alsa_input.x", "", "In")).label == "alsa_input.x"


def test_stream_source_records_only_that_stream() -> None:
    detection = PulseAudioDetection()
    source = detection.streamSource(AudioStream(7, "Game", "game", 123))
    assert source.label == "Game" and "--monitor-stream=7" in source.command and source.command[0] == "parec"
    assert detection.streamSource(AudioStream(8, "", "game", 1)).label == "game"


def test_a_full_scan_finds_devices_streams_and_the_game_stream(fake_pactl) -> None:
    fake_pactl("list_sources", SOURCES)
    fake_pactl("list_sink-inputs", SINK_INPUTS)
    fake_pactl("get-default-sink", "alsa_output.pci")
    detection = PulseAudioDetection()
    refreshed = []
    detection.refreshed.connect(lambda: refreshed.append(1))
    detection.refresh()
    assert refreshed == [1] and len(detection.devices) == 2
    assert detection.defaultOutput.node == "alsa_output.pci.monitor"
    assert detection.streamFor(WindowInfo(1, "G", "Game", "game", 123)).id == 7
