"""WASAPI endpoints and playback sessions for the shared audio-rule UI."""
import logging
import sys

from src.BackgroundDetection.AudioDetection import AudioDetection, AudioInfo, AudioStream
from src.Recorder.AudioFeeder import AudioSource

log = logging.getLogger(__name__)


class WindowsAudioDetection(AudioDetection):
    def listDevices(self):
        import soundcard
        try:
            return [AudioInfo(device.id, device.name, "Out" if device.isloopback else "In")
                    for device in soundcard.all_microphones(include_loopback=True)]
        except (OSError, RuntimeError) as exc:
            log.debug("Could not enumerate Windows audio endpoints: %s", exc)
            return []

    def listStreams(self):
        import winaudio
        try:
            return [AudioStream(s.pid, s.name, s.name, s.pid, s.state != 1) for s in winaudio.list_sessions() if s.pid]
        except (OSError, RuntimeError) as exc:
            log.debug("Could not enumerate Windows audio sessions: %s", exc)
            return []

    def queryDefaultOutput(self, devices):
        import soundcard
        try:
            default = soundcard.default_speaker()
            return next((d for d in devices if default and d.kind == "Out" and d.node == default.id), None)
        except (OSError, RuntimeError):
            return None

    def streamFor(self, window):
        # Two windows may have identical titles and executable names. Only accept the owning PID.
        if window is None or not window.pid or not window.executable:
            return None
        return next((AudioStream(s.id, s.app, window.executable, s.pid, s.corked)
                     for s in self.streams if s.pid == window.pid), None)

    def deviceSource(self, device):
        return AudioSource(device.label, (sys.executable, "-m", "src.Platforms.Windows.AudioInput",
                                          "endpoint", device.kind, device.node))

    def streamSource(self, stream):
        return AudioSource(stream.binary, (sys.executable, "-m", "src.Platforms.Windows.AudioInput",
                                           "process", str(stream.pid), stream.binary))
