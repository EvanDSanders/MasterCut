"""RecordingService with fake detection, fake capture and a fake audio backend (no ffmpeg, no threads of its own)."""

import time
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from Tests.support.fakes import FakeAudioDetection, FakeCapture, FakeDetection, FakeFrameSource, FakeProvider
from src.BackgroundDetection.AudioDetection import AudioInfo, AudioStream
from src.BackgroundDetection.Detection import WindowInfo
from src.Configuration.Config import Config
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.Window import Window
from src.Media.ClipInfo import AppSpan
from src.Recorder import RecordingService as module
from src.Recorder.Buffer import Chunk
from src.Recorder.RecordingService import GAME_AUDIO_NAME, IDLE_TEXT, RecordingService

GAME_RULE = Window(match_type="class", pattern="game", name="Game")
OTHER_RULE = Window(match_type="class", pattern="other", name="Other")
G = WindowInfo(1, "Game window", "game", "game.exe", 101)
O = WindowInfo(2, "Other window", "other", "other.exe", 102)
MIC = AudioInfo("alsa_input.yeti", "Yeti Microphone", "In")
DESKTOP = AudioInfo("alsa_output.pci.monitor", "Monitor of Speakers", "Out")


class Env:
    """The service and everything around it."""

    def __init__(self) -> None:
        Config.CONFIG["windows"] = [GAME_RULE, OTHER_RULE]
        self.detection = FakeDetection([GAME_RULE, OTHER_RULE])
        self.provider = FakeProvider([G, O])
        self.audio = FakeAudioDetection()
        self.service = RecordingService(self.detection, self.provider, self.audio)
        self.events: dict[str, list] = {"recording": [], "status": [], "error": [], "manual": [], "clip": []}
        s = self.service
        s.recordingChanged.connect(self.events["recording"].append)
        s.statusChanged.connect(self.events["status"].append)
        s.errorOccurred.connect(self.events["error"].append)
        s.manualChanged.connect(self.events["manual"].append)
        s.clipSaved.connect(lambda path, info: self.events["clip"].append((path, info)))

    def arm(self, *windows: WindowInfo) -> None:
        self.detection.open_windows = list(windows) or [G]
        self.detection.start()
        self.service.start()
        self.service.setEnabled(True)

    @property
    def capture(self) -> FakeCapture:
        return FakeCapture.instances[-1]

    def audioRules(self, *rules, devices=()) -> None:
        Config.CONFIG["audio"] = list(rules)
        self.audio.fake_devices = list(devices)
        self.audio.setRules(Config.getEnabledAudioDevices())


@pytest.fixture
def env(monkeypatch):
    FakeCapture.instances = []
    monkeypatch.setattr(module, "CaptureThread", FakeCapture)
    environment = Env()
    yield environment
    environment.service.shutdown()
    QCoreApplication.processEvents()


def test_idle_by_default(env) -> None:
    s = env.service
    assert not s.isRecording and not s.enabled and not s.isManual and s.status == IDLE_TEXT
    assert s.provider is env.provider


def test_arming_without_a_recorded_window_records_nothing(env) -> None:
    env.arm(O.__class__(5, "Unrelated", "x"))
    assert FakeCapture.instances == [] and not env.service.isRecording


def test_arming_with_a_recorded_window_starts_capture_on_it(env) -> None:
    env.arm(G)
    assert len(FakeCapture.instances) == 1 and env.service.isRecording
    assert env.capture.source.label == "Game window" and env.capture.directory == Config.getSettings().bufferDir
    assert env.events["recording"] == [True] and env.events["status"] == ["Recording: Game"]


def test_disarming_stops_an_automatic_recording(env) -> None:
    env.arm(G)
    env.service.setEnabled(False)
    assert not env.service.isRecording and env.events["recording"] == [True, False] and env.service.status == IDLE_TEXT
    env.service.setEnabled(False)
    assert env.events["recording"] == [True, False]


def test_a_second_matching_window_swaps_the_source_without_restarting(env) -> None:
    env.arm(G, O)
    first = env.capture
    env.detection.focus(G)
    env.detection.focus(O)
    assert len(FakeCapture.instances) == 1 and env.capture is first
    assert [s.label for s in first.sources][-1] == "Other window" and len(first.sources) >= 2
    assert env.service.status == "Recording: Other"


def test_losing_every_matching_window_stops_capture(env) -> None:
    env.arm(G)
    env.detection.open()
    assert not env.service.isRecording and env.events["recording"] == [True, False]


def test_a_new_game_after_a_stop_starts_a_new_capture(env) -> None:
    env.arm(G)
    env.detection.open()
    env.detection.open(O)
    assert len(FakeCapture.instances) == 2 and env.capture.source.label == "Other window"


def test_matched_games_are_logged_for_the_clip_metadata(env) -> None:
    env.arm(G, O)
    assert [names for _when, names in env.service._detected][-1] == ("Game", "Other")


def test_manual_recording_ignores_detection_and_reports_once(env) -> None:
    source = FakeFrameSource(label="Desktop")
    env.service.start()
    env.service.startManual(source)
    env.service.startManual(FakeFrameSource(label="Display 2"))
    assert env.service.isManual and env.service.isRecording and env.events["manual"] == [True]
    assert len(FakeCapture.instances) == 1 and [s.label for s in env.capture.sources] == ["Desktop", "Display 2"]
    assert env.service.status == "Recording: Display 2"
    env.detection.start()
    env.detection.open(G)
    assert len(FakeCapture.instances) == 1


def test_disarming_leaves_a_manual_recording_alone(env) -> None:
    env.arm(G)
    env.service.startManual(FakeFrameSource(label="Desktop"))
    env.service.setEnabled(False)
    assert env.service.isRecording


def test_stopping_manual_recording_returns_to_following_detection(env) -> None:
    env.arm(G)
    env.service.startManual(FakeFrameSource(label="Desktop"))
    env.service.stopManual()
    assert env.events["manual"] == [True, False] and not env.service.isManual
    assert env.service.isRecording and env.capture.source.label == "Game window"
    env.service.stopManual()
    assert env.events["manual"] == [True, False]


def test_manual_recording_without_detection_stops_cleanly(env) -> None:
    env.service.start()
    env.service.startManual(FakeFrameSource())
    env.service.stopManual()
    assert not env.service.isRecording and env.service.status == IDLE_TEXT


def test_only_encoder_settings_restart_capture(env) -> None:
    env.arm(G)
    Config.getSettings().clip_delay_s = 5
    env.service.applySettings()
    assert len(FakeCapture.instances) == 1
    Config.getSettings().fps = 60
    env.service.applySettings()
    assert len(FakeCapture.instances) == 2 and env.capture.settings.fps == 60 and env.service.isRecording


def test_audio_recheck_interval_follows_the_settings(env) -> None:
    Config.getSettings().audio_check_s = 9
    env.service.applySettings()
    assert env.audio._timer.interval() == 9000


def test_track_names_are_game_audio_then_enabled_rules(env) -> None:
    off = AudioInput(match_type="class", pattern="x", name="Off", enabled=False)
    env.audioRules(AudioInput(match_type="class", pattern="m", name="Mic"), off, AudioOutput(match_type="class", pattern="d", name="Desktop"))
    assert env.service._audioNames() == [GAME_AUDIO_NAME, "Mic", "Desktop"]
    assert RecordingService(None, env.provider)._audioNames() == []


def test_a_changed_track_list_restarts_but_a_changed_pattern_does_not(env) -> None:
    mic = AudioInput(match_type="substring", pattern="yeti", name="Mic")
    env.audioRules(mic, devices=[MIC])
    env.arm(G)
    assert env.capture.audioNames == [GAME_AUDIO_NAME, "Mic"]
    mic.pattern = "other"
    env.service.applyAudioLayout()
    assert len(FakeCapture.instances) == 1
    Config.CONFIG["audio"].append(AudioOutput(match_type="class", pattern="d", name="Desktop"))
    env.service.applyAudioLayout()
    assert len(FakeCapture.instances) == 2 and env.capture.audioNames == [GAME_AUDIO_NAME, "Mic", "Desktop"]


def test_audio_sources_per_track(env) -> None:
    mic = AudioInput(match_type="substring", pattern="yeti", name="Mic")
    absent = AudioInput(match_type="class", pattern="nothing", name="Absent")
    env.audio.fake_streams = [AudioStream(7, "Game", "game.exe", 101)]
    env.audioRules(mic, absent, devices=[MIC])
    env.arm(G)
    game, microphone, missing = env.capture.audioSources
    assert game.command[0] and "stream 7" in game.command[2]
    assert microphone is not None and "device alsa_input.yeti" in microphone.command[2]
    assert missing is None


def test_game_audio_is_silent_while_the_game_has_no_stream(env) -> None:
    env.arm(G)
    assert env.capture.audioSources == [None]


def test_audio_changes_are_pushed_to_the_running_capture(env) -> None:
    env.arm(G)
    env.audio.fake_streams = [AudioStream(7, "Game", "game.exe", 101)]
    env.audio.refresh()
    assert env.capture.audioSources[0] is not None


def test_desktop_game_audio_is_the_default_output_unless_a_rule_records_it(env) -> None:
    env.audio.fake_devices = [DESKTOP]
    env.audio.fake_default = DESKTOP
    env.audio.refresh()
    env.service.startManual(FakeFrameSource(), kind="desktop")
    assert "device alsa_output.pci.monitor" in env.capture.audioSources[0].command[2]
    rule = AudioOutput(match_type="class", pattern=DESKTOP.node, name="Speakers")
    env.audioRules(rule, devices=[DESKTOP])
    env.audio.fake_default = DESKTOP
    env.audio.refresh()
    env.service.stopManual()
    env.service.startManual(FakeFrameSource(), kind="desktop")
    assert env.capture.audioSources[0] is None and env.capture.audioSources[1] is not None


def test_a_picked_window_uses_that_applications_stream(env) -> None:
    env.audio.fake_streams = [AudioStream(3, "Other", "other.exe", 102)]
    env.audio.refresh()
    env.service.startManual(FakeFrameSource(label="Other window"), "Other", "window", O)
    assert "stream 3" in env.capture.audioSources[0].command[2]


def test_a_device_joining_and_leaving_is_logged_per_session(env) -> None:
    env.arm(G)
    session = env.capture.sessionMs
    env.capture.audioState.emit(0, True, 1000.0)
    env.capture.audioState.emit(0, False, 1010.0)
    env.capture.audioState.emit(5, True, 1020.0)
    names, logs = env.service._audioLogs[session]
    assert names == [GAME_AUDIO_NAME] and logs == [[(1000.0, True), (1010.0, False)]]
    assert env.service._audioInfo(12345, 0, 10) == []


def test_only_the_latest_sessions_are_remembered(env) -> None:
    env.arm(G)
    for _ in range(6):
        env.service.setEnabled(False)
        env.service.setEnabled(True)
    assert len(env.service._audioLogs) == 4


def _service() -> RecordingService:
    return RecordingService(None, FakeProvider())


def test_spans_clip_to_the_window_and_skip_gaps() -> None:
    s = _service()
    s._timeline = [(100.0, "A"), (110.0, "B"), (120.0, None), (125.0, "B")]
    spans = s._spans(105.0, 130.0)
    assert [(x.game, round(x.start_s, 3), round(x.end_s, 3)) for x in spans] == [("A", 0.0, 5.0), ("B", 5.0, 15.0), ("B", 20.0, 25.0)]


def test_adjacent_spans_of_one_game_merge() -> None:
    s = _service()
    s._timeline = [(100.0, "A"), (110.0, "A")]
    assert [(x.game, x.start_s, x.end_s) for x in s._spans(100.0, 120.0)] == [("A", 0.0, 20.0)]


def test_a_game_that_ended_before_the_clip_is_not_in_it() -> None:
    s = _service()
    s._timeline = [(10.0, "A"), (20.0, None)]
    assert s._spans(50.0, 60.0) == []


def _chunks(start: float, count: int, session: int, length: float = 1.0, folder: Path | None = None) -> list[Chunk]:
    return [Chunk((folder or Path("x")) / f"{i}.mkv", start + i * length, start + (i + 1) * length, session) for i in range(count)]


def test_clip_info_gathers_games_other_detections_and_audio() -> None:
    s = _service()
    s._kind = "window"
    s._timeline = [(100.0, "A"), (110.0, "B"), (120.0, None)]
    s._detected = [(90.0, ("A",)), (112.0, ("A", "B", "C"))]
    s._audioLogs[7] = ([GAME_AUDIO_NAME, "Mic"], [[(95.0, True)], [(103.0, True), (110.0, False), (118.0, True)]])
    settings = Config.getSettings()
    info = s._buildInfo(_chunks(100.0, 25, 7), settings)
    assert info.game == "B" and info.other_detected == ["C"]
    assert [(x.game, x.start_s, x.end_s) for x in info.spans] == [("A", 0.0, 10.0), ("B", 10.0, 20.0)]
    assert info.duration_s == 25.0 and info.name == f"Clip{info.id}" and len(info.id) == 6
    assert info.start == datetime.fromtimestamp(100.0, timezone.utc) and info.created == datetime.fromtimestamp(125.0, timezone.utc)
    assert info.audio_tracks == [GAME_AUDIO_NAME, "Mic"]
    assert [(t.start_s, t.end_s) for t in info.audio[0].connected] == [(0.0, 25.0)]
    assert [(t.start_s, t.end_s) for t in info.audio[1].connected] == [(3.0, 10.0), (18.0, 25.0)]
    assert (info.width, info.height, info.fps, info.bitrate_mbps) == (1920, 1080, 30, 8) and info.source == "window"


def test_clip_info_without_a_timeline_uses_the_last_game_or_unknown() -> None:
    s = _service()
    assert s._buildInfo(_chunks(100.0, 2, 1), Config.getSettings()).game == "Unknown"
    s._lastGame = "Earlier"
    assert s._buildInfo(_chunks(100.0, 2, 1), Config.getSettings()).game == "Earlier"


def test_logging_a_game_ignores_repeats_and_drops_old_entries() -> None:
    s = _service()
    s._logGame("A")
    s._logGame("A")
    assert len(s._timeline) == 1 and s._lastGame == "A"
    s._logGame(None)
    assert s._lastGame == "A"
    old = time.time() - Config.getSettings().history_s - 5000
    s._timeline = [(old, "X"), (old + 1, "Y"), (time.time() - 1, "Z")]
    s._logGame("W")
    assert [g for _t, g in s._timeline] == ["Y", "Z", "W"]  # the entry in force at the horizon is kept


def test_disk_reserve_is_half_a_gigabyte_or_two_clips() -> None:
    settings = Config.getSettings()
    assert RecordingService._reserve(settings) == module.MIN_FREE_BYTES
    settings.bitrate_mbps, settings.clip_duration_s = 12, 180
    assert RecordingService._reserve(settings) == 12 * 1_000_000 // 8 * 180 * 2


def test_existing_parent_walks_up_to_a_real_folder(tmp_path: Path) -> None:
    assert RecordingService._existingParent(tmp_path / "a" / "b" / "c") == tmp_path
    assert RecordingService._existingParent(tmp_path) == tmp_path


def test_memory_use_is_measured_on_linux(env) -> None:
    assert env.service._memoryMb() > 1


def _disk(free: int):
    return lambda _path: types.SimpleNamespace(free=free)


def test_too_little_disk_blocks_recording_until_unblocked(env, monkeypatch) -> None:
    monkeypatch.setattr(module.shutil, "disk_usage", _disk(1024))
    env.arm(G)
    assert FakeCapture.instances == [] and "free disk space" in env.events["error"][0]
    assert env.provider.created[0].closed == 1
    env.detection.focus(G)
    assert FakeCapture.instances == []
    monkeypatch.setattr(module.shutil, "disk_usage", _disk(10**12))
    env.service.unblock()
    assert len(FakeCapture.instances) == 1 and env.service.isRecording


def test_maintenance_stops_recording_when_the_disk_fills(env, monkeypatch) -> None:
    env.arm(G)
    monkeypatch.setattr(module.shutil, "disk_usage", _disk(1024))
    env.service._maintain()
    assert not env.service.isRecording and "disk space is low" in env.events["error"][-1]
    assert env.service._blocked


def test_maintenance_stops_recording_over_the_memory_limit(env, monkeypatch) -> None:
    env.arm(G)
    monkeypatch.setattr(env.service, "_memoryMb", lambda: 5000.0)
    env.service._maintain()
    assert not env.service.isRecording and "memory use 5000 MB passed the 2048 MB limit" in env.events["error"][-1]


def test_maintenance_prunes_the_buffer(env, chunk_dir) -> None:
    settings = Config.getSettings()
    settings.history_s = 60
    chunk_dir(1_000_000, 3, settings.bufferDir)
    env.service._maintain()
    assert list(settings.bufferDir.iterdir()) == []


def test_a_closed_picked_window_ends_the_manual_recording(env) -> None:
    env.service.start()
    env.service.startManual(FakeFrameSource(), "Other", "window", O)
    env.service._maintain()
    assert env.service.isManual
    env.provider.windows = [G]
    env.service._maintain()
    assert not env.service.isManual and not env.service.isRecording
    assert env.events["manual"] == [True, False] and "window was closed" in env.events["error"][-1]


def test_a_capture_failure_is_reported_and_retried(env) -> None:
    env.arm(G)
    env.capture.failed.emit("ffmpeg stopped")
    assert not env.service.isRecording and env.events["error"] == ["Recording stopped: ffmpeg stopped"]
    assert env.service._retry.isActive()
    env.service._retry.timeout.emit()
    assert len(FakeCapture.instances) == 2 and env.service.isRecording


def test_unblock_without_a_block_just_syncs(env) -> None:
    env.service.start()
    env.service.unblock()
    assert env.service._blocked is False


def test_status_is_announced_only_when_it_changes(env) -> None:
    env.service._setStatus(IDLE_TEXT)
    env.service._setStatus("Recording: X")
    env.service._setStatus("Recording: X")
    assert env.events["status"] == ["Recording: X"]


def test_the_buffer_view_uses_the_current_settings(env) -> None:
    settings = Config.getSettings()
    settings.chunk_s, settings.history_s = 3, 120
    buffer = env.service.buffer
    assert (buffer.directory, buffer.chunkSeconds, buffer.historySeconds) == (settings.bufferDir, 3, 120)


def _fill_buffer(count: int = 4, age: float = 30.0) -> list[Chunk]:
    """Write chunk files that ended ``age`` seconds ago into the buffer folder."""
    settings = Config.getSettings()
    settings.chunk_s = 1
    settings.bufferDir.mkdir(parents=True, exist_ok=True)
    session = int((time.time() - age - count) * 1000)
    for index in range(count):
        (settings.bufferDir / f"buf_{session}_{index:06d}.mkv").write_bytes(b"x")
    return module.Buffer(settings.bufferDir, 1, 3600).chunks()


def _wait(qtbot, condition, timeout: int = 5000) -> None:
    qtbot.waitUntil(lambda: bool(condition()), timeout=timeout)


def test_taking_a_clip_without_footage_is_an_error(env, qtbot) -> None:
    env.service.takeClip()
    _wait(qtbot, lambda: env.events["error"])
    assert env.events["error"] == ["No footage in the buffer yet."]


def test_a_clip_is_assembled_with_a_thumbnail_and_the_pins_are_released(env, qtbot, monkeypatch) -> None:
    chunks = _fill_buffer(20)
    built: dict = {}

    def assemble(selected, info, dest):
        built.update(chunks=selected, info=info, dest=dest, pinned=dict(env.service._pins))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"clip")
        return dest

    def thumbnail(source, dest, height):
        built["thumb"] = (source, height)
        dest.write_bytes(b"jpg")

    monkeypatch.setattr(module.Clipper, "assemble", assemble)
    monkeypatch.setattr(module, "makeThumbnail", thumbnail)
    Config.getSettings().clip_duration_s = 15
    env.service.takeClip()
    _wait(qtbot, lambda: env.events["clip"])
    path, info = env.events["clip"][0]
    assert [c.path for c in built["chunks"]] == [c.path for c in chunks[-15:]]
    assert all(built["pinned"][c.path] == 1 for c in built["chunks"])
    assert path == str(built["dest"]) and built["dest"].parent.name == "Unknown"
    assert info.thumbnail == f"Clip{info.id}.jpg" and (built["dest"].parent / info.thumbnail).read_bytes() == b"jpg"
    assert built["thumb"][1] == Config.getSettings().thumbnail_height
    _wait(qtbot, lambda: not env.service._jobs)
    assert sum(env.service._pins.values()) == 0


def test_a_failed_thumbnail_still_saves_the_clip(env, qtbot, monkeypatch) -> None:
    _fill_buffer()

    def assemble(selected, info, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"clip")
        return dest

    def broken(source, dest, height):
        raise RuntimeError("no frame")

    monkeypatch.setattr(module.Clipper, "assemble", assemble)
    monkeypatch.setattr(module, "makeThumbnail", broken)
    env.service.takeClip()
    _wait(qtbot, lambda: env.events["clip"])
    assert env.events["clip"][0][1].thumbnail is None and env.events["error"] == []


def test_a_failed_assembly_reports_the_error_and_releases_the_pins(env, qtbot, monkeypatch) -> None:
    _fill_buffer()

    def assemble(selected, info, dest):
        raise RuntimeError("ffmpeg died")

    monkeypatch.setattr(module.Clipper, "assemble", assemble)
    monkeypatch.setattr(module, "makeThumbnail", lambda source, dest, height: dest.write_bytes(b"jpg"))
    env.service.takeClip()
    _wait(qtbot, lambda: env.events["error"])
    assert env.events["error"] == ["ffmpeg died"] and env.events["clip"] == []
    _wait(qtbot, lambda: not env.service._jobs)
    assert sum(env.service._pins.values()) == 0
    assert not list(Config.getSettings().appClipsDir.rglob("*.jpg"))


def test_the_clip_delay_postpones_the_cut(env, qtbot, monkeypatch) -> None:
    _fill_buffer()
    Config.getSettings().clip_delay_s = 1
    started = time.monotonic()
    monkeypatch.setattr(module.Clipper, "assemble", lambda selected, info, dest: (dest.parent.mkdir(parents=True, exist_ok=True), dest.write_bytes(b"c"), dest)[2])
    monkeypatch.setattr(module, "makeThumbnail", lambda *a: (_ for _ in ()).throw(RuntimeError("skip")))
    env.service.takeClip()
    _wait(qtbot, lambda: env.events["clip"])
    assert time.monotonic() - started >= 0.9


def test_shutdown_stops_capture_and_waits_for_clip_jobs(env, qtbot) -> None:
    env.arm(G)
    env.service.shutdown()
    assert not env.service.isRecording and not env.service._maintenance.isActive()
