"""PulseAudio / PipeWire (pulse compatible) audio detection through ``pactl`` and ``parec``."""

import json
import os
import subprocess
from typing import Any, Optional

from PySide6.QtCore import QObject

from src.BackgroundDetection.AudioDetection import AudioDetection, AudioInfo, AudioStream
from src.Recorder.AudioFeeder import CHANNELS, SAMPLE_RATE, AudioSource

TIMEOUT_S: float = 3.0
"""Longest wait for ``pactl``."""

LATENCY_MS: int = 20
"""Record buffer size requested from the server."""


def _pactl(*arguments: str) -> list[dict[str, Any]]:
    """Run ``pactl --format=json`` and return the parsed list, or an empty list on any failure.

    Args:
        arguments: ``pactl`` arguments after ``--format=json``.
    """
    environment: dict[str, str] = {**os.environ, "LC_ALL": "C.UTF-8"}
    try:
        result = subprocess.run(
            ["pactl", "--format=json", *arguments], capture_output=True, timeout=TIMEOUT_S, env=environment
        )
        parsed: Any = json.loads(result.stdout.decode("utf-8", "replace"))
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _record(*arguments: str) -> tuple[str, ...]:
    """Build the ``parec`` command for raw 48 kHz stereo s16le on stdout."""
    return (
        "parec", *arguments, "--format=s16le", f"--rate={SAMPLE_RATE}", f"--channels={CHANNELS}",
        f"--latency-msec={LATENCY_MS}",
    )


class PulseAudioDetection(AudioDetection):
    """Audio detection for PulseAudio and PipeWire.

    Capture devices are inputs; the ``.monitor`` source of an output carries what that
    output plays, so it is an ``Out`` device. An application's own sound is read from
    its playback stream with ``parec --monitor-stream``.
    """

    def __init__(self, parent: Optional[QObject] = None) -> None:
        """Create the detector."""
        super().__init__(parent)

    def listDevices(self) -> list[AudioInfo]:
        """Return the sources reported by the sound server."""
        devices: list[AudioInfo] = []
        for source in _pactl("list", "sources"):
            node: str = str(source.get("name", ""))
            if node:
                kind = "Out" if node.endswith(".monitor") else "In"
                devices.append(AudioInfo(node, str(source.get("description", "")), kind))
        return devices

    def listStreams(self) -> list[AudioStream]:
        """Return the playback streams reported by the sound server."""
        streams: list[AudioStream] = []
        for item in _pactl("list", "sink-inputs"):
            properties: dict[str, Any] = item.get("properties", {})
            try:
                pid: int = int(properties.get("application.process.id", 0))
            except (TypeError, ValueError):
                pid = 0
            streams.append(
                AudioStream(
                    int(item["index"]),
                    str(properties.get("application.name", "")),
                    os.path.basename(str(properties.get("application.process.binary", ""))),
                    pid,
                    bool(item.get("corked", False)),
                )
            )
        return streams

    def queryDefaultOutput(self, devices: list[AudioInfo]) -> Optional[AudioInfo]:
        """Return the monitor of the default sink."""
        try:
            result = subprocess.run(["pactl", "get-default-sink"], capture_output=True, timeout=TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired):
            return None
        sink: str = result.stdout.decode("utf-8", "replace").strip()
        return next((d for d in devices if d.kind == "Out" and d.node == sink + ".monitor"), None)

    def deviceSource(self, device: AudioInfo) -> AudioSource:
        """Record the source named by ``device``."""
        return AudioSource(device.description or device.node, _record("-d", device.node))

    def streamSource(self, stream: AudioStream) -> AudioSource:
        """Record only ``stream``."""
        return AudioSource(stream.app or stream.binary, _record(f"--monitor-stream={stream.id}"))
