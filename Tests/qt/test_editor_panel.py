"""The editor panel: loading, exporting, saving, playback control and the worker threads."""

import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from src.Configuration.Config import Config
from src.Media.ClipInfo import AudioTrackInfo, ClipInfo, TimeSpan, readInfo, writeInfo
from src.Media.Audio import decodeAudioStream
from src.Media.Export import ExportTrack
from src.Media.Probe import probe
from src.UI.Editor import Editor as module
from src.UI.Editor.Editor import LOOP_CLIP, PLAY_CLIP, PLAY_VIDEO, AudioLoader, Editor, ExportWorker


class Box:
    """Records the message boxes the editor shows."""

    def __init__(self, monkeypatch) -> None:
        self.shown: list[tuple[str, str, str]] = []
        self.answer = QMessageBox.StandardButton.Yes
        for kind in ("warning", "information"):
            monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, k=kind, *a: self.shown.append((k, title, text)))
        monkeypatch.setattr(QMessageBox, "question", lambda *args, **kw: (self.shown.append(("question", args[1], args[2])), self.answer)[1])

    def kinds(self) -> list[str]:
        return [kind for kind, _title, _text in self.shown]


@pytest.fixture
def box(monkeypatch) -> Box:
    return Box(monkeypatch)


@pytest.fixture
def editor(qtbot, box):
    widget = Editor()
    qtbot.addWidget(widget)
    widget.Player = Mock(isPlaying=False, position=0)
    widget._mixer = Mock()
    widget.written = []
    widget.clipWritten.connect(widget.written.append)
    yield widget
    widget.shutdown()


def _ready(qtbot, editor: Editor) -> None:
    qtbot.waitUntil(editor.Export.isEnabled, timeout=15000)


def _done(qtbot, editor: Editor) -> None:
    qtbot.waitUntil(lambda: editor._exporter is None, timeout=20000)


def _managed(sample_video: Path, name: str = "ClipAAA111.mkv") -> Path:
    folder = Config.getSettings().storage_root / "Clips" / "Apps" / "Game"
    folder.mkdir(parents=True)
    clip = folder / name
    shutil.copyfile(sample_video, clip)
    return clip


def _tag(clip: Path, mic: bool = False) -> ClipInfo:
    start = datetime(2026, 3, 5, 12, tzinfo=timezone.utc)
    info = ClipInfo(
        id="AAA111", name="Tagged", start=start, created=start, duration_s=1.0, game="Game",
        audio=[
            AudioTrackInfo(name="Game", connected=[TimeSpan(start_s=0, end_s=1.0)]),
            AudioTrackInfo(name="Mic", connected=[TimeSpan(start_s=0, end_s=1.0)] if mic else []),
        ],
    )
    writeInfo(clip, info)
    return info


def test_load_a_plain_video(qtbot, editor: Editor, sample_video: Path) -> None:
    assert not editor.Export.isEnabled() and not editor.SaveNew.isEnabled() and not editor.Save.isEnabled()
    assert editor.loadFile(str(sample_video)) is True
    assert editor.Name.text() == "sample" and editor.comboBox.currentText() == "MKV"
    editor.Player.load.assert_called_once_with(str(sample_video))
    assert editor.VideoTrack.duration > 900 and [t.displayName for t in editor.AudioTracks.tracks()] == ["Game", "Mic"]
    assert not editor.Export.isEnabled()
    _ready(qtbot, editor)
    assert editor.SaveNew.isEnabled() and not editor.Save.isEnabled()
    assert "Only clips in the Clips folder" in editor.Save.toolTip()
    assert all(t.data is not None for t in editor.AudioTracks.tracks())


def test_a_file_that_cannot_be_opened_is_reported_and_keeps_the_old_state(editor: Editor, box: Box, tmp_path: Path) -> None:
    broken = tmp_path / "broken.mkv"
    broken.write_bytes(b"nope")
    assert editor.loadFile(str(broken)) is False
    assert box.kinds() == ["warning"] and "Could not open" in box.shown[0][2]
    assert editor._source is None and not editor.Export.isEnabled()


@pytest.mark.ffmpeg
def test_a_managed_clip_with_metadata_hides_unused_tracks_and_allows_save(qtbot, editor: Editor, sample_video: Path) -> None:
    clip = _managed(sample_video)
    _tag(clip)
    editor.loadFile(str(clip))
    assert editor.Name.text() == "Tagged"
    assert [t.unused for t in editor.AudioTracks.tracks()] == [False, True]
    _ready(qtbot, editor)
    assert editor.Save.isEnabled() and editor.Save.toolTip() == ""
    assert editor.AudioTracks.tracks()[1].data is None


def test_import_loads_and_announces(qtbot, editor: Editor, sample_video: Path, monkeypatch) -> None:
    seen = []
    editor.imported.connect(seen.append)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
    editor.Import.click()
    assert seen == [] and editor._source is None
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(sample_video), ""))
    editor.Import.click()
    assert seen == [str(sample_video)] and editor._lastDir == str(sample_video.parent)


def test_unknown_formats_leave_the_format_combo_alone(editor: Editor) -> None:
    editor._syncFormat(".avi")
    assert editor._comboSuffix() == ".mp4"
    editor._syncFormat(".MKV")
    assert editor._comboSuffix() == ".mkv"


def test_export_adds_the_missing_extension_and_reports_success(qtbot, editor: Editor, box: Box, sample_video: Path, tmp_path: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    target = tmp_path / "out" / "mine"
    target.parent.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), "MP4 (*.mp4)"))
    editor.Export.click()
    assert not editor.Export.isEnabled()
    _done(qtbot, editor)
    out = target.with_suffix(".mp4")
    assert out.is_file() and editor.written == [str(out)] and box.kinds() == ["information"]
    assert editor.Name.text() == "mine" and editor.comboBox.currentText() == "MP4"
    assert probe(str(out)).audioNames == ["Mix"] and editor.Export.isEnabled()
    assert readInfo(out).audio_tracks == ["Mix"]


def test_export_writes_only_the_chosen_region_and_new_clip_information(qtbot, editor: Editor, sample_video: Path, tmp_path: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    editor.VideoTrack._start, editor.VideoTrack._end = 200, 800
    editor.AudioTracks.tracks()[0].setMuted(True)
    out = tmp_path / "region.mkv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(out), "MKV (*.mkv)"))
    editor.exportCurrent()
    _done(qtbot, editor)
    media = probe(str(out))
    assert abs(media.durationMs - 600) <= 120 and media.audioNames == ["Mix"]
    info = readInfo(out)
    assert info.game == "Imported" and info.name == "region" and abs(info.duration_s - 0.6) < 1e-6
    assert info.audio_tracks == ["Mix"] and (info.width, info.height) == (64, 48)


def test_cancelled_export_does_nothing(qtbot, editor: Editor, sample_video: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: ("", ""))
    editor.exportCurrent()
    assert editor._exporter is None and editor.written == []


def test_the_default_export_name_never_points_at_the_source(qtbot, editor: Editor, sample_video: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    proposed = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (proposed.append(args[2]), ("", ""))[1])
    editor.exportCurrent()
    assert Path(proposed[0]).name == "sample-trim.mkv"


def test_export_without_a_loaded_file_does_nothing(editor: Editor, monkeypatch) -> None:
    called = Mock()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", called)
    editor.exportCurrent()
    editor.saveNew()
    editor.saveClip()
    called.assert_not_called()


def test_save_new_writes_to_the_exports_folder(qtbot, editor: Editor, sample_video: Path) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    editor.Name.setText("My/Clip: best")
    editor.saveNew()
    _done(qtbot, editor)
    (out,) = Config.getSettings().exportDir.iterdir()
    assert re.fullmatch(r"Clip_My_Clip_ best_[A-Z0-9]{3}\.mkv", out.name)
    assert readInfo(out).name == out.stem and editor.written == [str(out)]
    assert probe(str(out)).audioNames == ["Mix"]
    assert readInfo(out).audio_tracks == ["Mix"]


def test_save_new_picks_another_name_when_the_first_exists(qtbot, editor: Editor, sample_video: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    folder = Config.getSettings().exportDir
    folder.mkdir(parents=True)
    (folder / "Clip_x_AAA.mkv").write_bytes(b"taken")
    names = iter(["Clip_x_AAA.mkv", "Clip_x_BBB.mkv"])
    monkeypatch.setattr(Editor, "_exportName", staticmethod(lambda name, suffix: next(names)))
    editor.saveNew()
    _done(qtbot, editor)
    assert sorted(p.name for p in folder.iterdir()) == ["Clip_x_AAA.mkv", "Clip_x_BBB.mkv"]
    assert (folder / "Clip_x_AAA.mkv").read_bytes() == b"taken"


def test_save_new_reports_a_folder_that_cannot_be_created(qtbot, editor: Editor, box: Box, sample_video: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    monkeypatch.setattr(Path, "mkdir", Mock(side_effect=PermissionError("read-only")))
    editor.saveNew()
    assert box.kinds() == ["warning"] and "read-only" in box.shown[0][2] and editor._exporter is None


def test_export_names() -> None:
    name = Editor._exportName("Boss", ".mp4")
    assert re.fullmatch(r"Clip_Boss_[A-Z0-9]{3}\.mp4", name)


def test_only_clips_inside_the_clips_folder_are_managed(editor: Editor, sample_video: Path) -> None:
    assert not editor._isManaged()
    editor._source = str(sample_video)
    assert not editor._isManaged()
    editor._source = str(Config.getSettings().storage_root / "Clips" / "Exports" / "x.mkv")
    assert editor._isManaged()


def test_save_refuses_to_replace_a_clip_outside_the_clips_folder(qtbot, editor: Editor, box: Box, sample_video: Path) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    editor.saveClip()
    assert box.shown == [] and editor._exporter is None


@pytest.mark.ffmpeg
def test_save_replaces_the_clip_after_confirmation_and_reloads_it(qtbot, editor: Editor, box: Box, sample_video: Path) -> None:
    clip = _managed(sample_video)
    _tag(clip, mic=True)
    editor.loadFile(str(clip))
    _ready(qtbot, editor)
    editor.VideoTrack._start, editor.VideoTrack._end = 0, 500
    box.answer = QMessageBox.StandardButton.No
    editor.saveClip()
    assert box.kinds() == ["question"] and editor._exporter is None
    box.answer = QMessageBox.StandardButton.Yes
    editor.saveClip()
    editor.Player.clear.assert_called()
    _done(qtbot, editor)
    assert abs(probe(str(clip)).durationMs - 500) <= 120
    assert probe(str(clip)).audioNames == ["Game", "Mic"]
    info = readInfo(clip)
    assert info.id == "AAA111" and info.name == "Tagged" and abs(info.duration_s - 0.5) < 1e-6
    assert editor.written == [str(clip)] and editor._source == str(clip)
    assert not list(clip.parent.glob("*.part*"))
    assert "information" not in box.kinds()


@pytest.mark.ffmpeg
def test_a_failed_save_leaves_the_original_untouched(qtbot, editor: Editor, box: Box, sample_video: Path, monkeypatch) -> None:
    clip = _managed(sample_video)
    _tag(clip, mic=True)
    editor.loadFile(str(clip))
    _ready(qtbot, editor)
    before = clip.read_bytes()
    monkeypatch.setattr(module, "exportClip", Mock(side_effect=ValueError("encoder exploded")))
    editor.saveClip()
    _done(qtbot, editor)
    assert clip.read_bytes() == before and not list(clip.parent.glob("*.part*"))
    assert "warning" in box.kinds() and "encoder exploded" in box.shown[-1][2]
    editor.Player.load.assert_called_with(str(clip))
    assert editor.written == []


def test_a_failed_export_is_reported_and_the_button_comes_back(qtbot, editor: Editor, box: Box, sample_video: Path, tmp_path: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    monkeypatch.setattr(module, "exportClip", Mock(side_effect=RuntimeError("disk full")))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "x.mp4"), "MP4 (*.mp4)"))
    editor.Export.click()
    _done(qtbot, editor)
    assert box.shown[-1][:2] == ("warning", "Export failed") and "disk full" in box.shown[-1][2]
    assert editor.Export.isEnabled()


def test_export_info_for_a_plain_file_names_unnamed_tracks(editor: Editor, sample_video: Path) -> None:
    editor.loadFile(str(sample_video))
    editor._info.audioNames = ["", "Mic"]
    for track in editor.AudioTracks.tracks():
        track.setData(decodeAudioStream(str(sample_video), track.index, track.name))
    editor.VideoTrack._start, editor.VideoTrack._end = 100, 600
    info = editor._buildInfo("NEW111", "Cut")
    assert (info.id, info.name, info.game, info.duration_s) == ("NEW111", "Cut", "Imported", 0.5)
    assert info.audio_tracks == ["Track 1", "Mic"] and info.fps == 10 and (info.width, info.height) == (64, 48)
    assert all(t.connected[0].end_s == 0.5 for t in info.audio)


@pytest.fixture
def playing(editor: Editor, sample_video: Path) -> Editor:
    editor.loadFile(str(sample_video))
    editor.VideoTrack._start, editor.VideoTrack._end = 200, 600
    return editor


def test_play_pause_needs_a_loaded_file(editor: Editor) -> None:
    editor.togglePlay()
    editor.Player.toggle.assert_not_called()


def test_playing_the_whole_video_does_not_jump(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_VIDEO)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.position = 900
    playing.togglePlay()
    playing.Player.seek.assert_not_called()
    playing.Player.toggle.assert_called_once()
    assert playing.playbackMode == PLAY_VIDEO and not playing.VideoTrack._clamp


@pytest.mark.parametrize("position", [50, 600, 900])
def test_playing_a_clip_from_outside_it_starts_at_its_start(playing: Editor, position: int) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_CLIP)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.position = position
    playing.togglePlay()
    playing.Player.seek.assert_called_once_with(200)
    assert playing.VideoTrack._clamp


def test_playing_a_clip_from_inside_it_does_not_jump(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_CLIP)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.position = 300
    playing.togglePlay()
    playing.Player.seek.assert_not_called()


def test_pausing_never_jumps(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_CLIP)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.isPlaying, playing.Player.position = True, 900
    playing.togglePlay()
    playing.Player.seek.assert_not_called()


def test_player_position_moves_the_playheads(playing: Editor) -> None:
    playing._onPlayerPosition(350)
    assert playing.VideoTrack.position == 350 and all(t._position == 350 for t in playing.AudioTracks.tracks())
    playing._mixer.sync.assert_not_called()


def test_a_playing_video_keeps_the_mixer_in_step(playing: Editor) -> None:
    playing.Player.isPlaying = True
    playing._onPlayerPosition(350)
    playing._mixer.sync.assert_called_once_with(350)


def test_clip_playback_stops_at_the_end_tab(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_CLIP)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.isPlaying = True
    playing._onPlayerPosition(650)
    playing.Player.pause.assert_called_once()
    playing.Player.seek.assert_called_with(600)
    playing._mixer.sync.assert_called_with(600, force=True)


def test_looping_goes_back_to_the_start_and_plays_on(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(LOOP_CLIP)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.isPlaying = True
    playing._onPlayerPosition(601)
    playing.Player.seek.assert_called_with(200)
    playing.Player.play.assert_called_once()
    playing.Player.pause.assert_not_called()


def test_whole_video_playback_ignores_the_end_tab(playing: Editor) -> None:
    playing.PlayBackMode.setCurrentIndex(PLAY_VIDEO)
    playing.Player.reset_mock()
    playing._mixer.reset_mock()
    playing.Player.isPlaying = True
    playing._onPlayerPosition(900)
    playing.Player.pause.assert_not_called()


def test_the_mixer_follows_the_player_state(playing: Editor) -> None:
    playing.Player.position = 420
    playing._onPlayingChanged(True)
    playing._mixer.play.assert_called_once_with(420)
    playing._onPlayingChanged(False)
    assert playing._mixer.pause.called


def test_seeking_moves_player_tracks_and_mixer(playing: Editor) -> None:
    playing._onSeekRequested(333)
    playing.Player.seek.assert_called_with(333)
    playing._mixer.sync.assert_called_with(333, force=True)
    assert all(t._position == 333 for t in playing.AudioTracks.tracks())


def test_region_changes_reach_the_audio_tracks(playing: Editor) -> None:
    playing._onRegionChanged(0)
    assert all((t._start, t._end) == (200, 600) for t in playing.AudioTracks.tracks())


def test_space_toggles_playback(qtbot, playing: Editor) -> None:
    from PySide6.QtGui import QShortcut

    (shortcut,) = [s for s in playing.findChildren(QShortcut)]
    shortcut.activated.emit()
    playing.Player.toggle.assert_called_once()


def test_audio_messages_from_strangers_are_ignored(editor: Editor, box: Box, sample_video: Path) -> None:
    editor.loadFile(str(sample_video))
    editor._audioReady(decodeAudioStream(str(sample_video), 0, "Game"))
    editor._audioFailed("who knows")
    assert editor.AudioTracks.tracks()[0].data is None and box.shown == []


def test_a_decode_failure_is_shown(qtbot, editor: Editor, box: Box, sample_video: Path, monkeypatch) -> None:
    monkeypatch.setattr(module, "decodeAudioStream", Mock(side_effect=RuntimeError("bad stream")))
    editor.loadFile(str(sample_video))
    qtbot.waitUntil(lambda: "warning" in box.kinds(), timeout=10000)
    assert box.shown[-1][1] == "Audio failed" and "bad stream" in box.shown[-1][2]


def test_loading_another_file_stops_the_previous_decode(qtbot, editor: Editor, sample_video: Path) -> None:
    editor.loadFile(str(sample_video))
    first = editor._loader
    editor.loadFile(str(sample_video))
    assert editor._loader is not first
    _ready(qtbot, editor)


def test_audio_loader_decodes_every_stream_except_skipped_ones(qtbot, sample_video: Path) -> None:
    loaded, failed = [], []
    loader = AudioLoader(str(sample_video), ["Game", "Mic"], frozenset({0}))
    loader.streamLoaded.connect(loaded.append)
    loader.failed.connect(failed.append)
    loader.start()
    qtbot.waitUntil(lambda: loader.isFinished(), timeout=10000)
    qtbot.waitUntil(lambda: bool(loaded), timeout=2000)
    assert [d.index for d in loaded] == [1] and loaded[0].name == "Mic" and failed == []


def test_audio_loader_reports_a_failure(qtbot, tmp_path: Path) -> None:
    failed = []
    loader = AudioLoader(str(tmp_path / "missing.mkv"), ["x"])
    loader.failed.connect(failed.append)
    loader.start()
    qtbot.waitUntil(lambda: bool(failed), timeout=10000)


def test_a_cancelled_audio_loader_emits_nothing(qtbot, sample_video: Path) -> None:
    loaded = []
    loader = AudioLoader(str(sample_video), ["Game", "Mic"])
    loader.streamLoaded.connect(loaded.append)
    loader.cancel()
    loader.start()
    qtbot.waitUntil(lambda: loader.isFinished(), timeout=10000)
    assert loaded == []


def test_export_worker_renames_over_the_final_file(qtbot, sample_video: Path, tmp_path: Path) -> None:
    final, temp = tmp_path / "final.mp4", tmp_path / "temp.mp4"
    final.write_bytes(b"old")
    done = []
    worker = ExportWorker(str(sample_video), str(temp), 0, 500, [], None, str(final))
    worker.succeeded.connect(done.append)
    worker.start()
    qtbot.waitUntil(lambda: bool(done), timeout=15000)
    assert done == [str(final)] and probe(str(final)).durationMs > 0 and not temp.exists()


def test_a_failed_export_worker_removes_its_temporary_file_and_keeps_the_final(qtbot, sample_video: Path, tmp_path: Path) -> None:
    final, temp = tmp_path / "final.mp4", tmp_path / "temp.mp4"
    final.write_bytes(b"old")
    failed = []
    worker = ExportWorker(str(sample_video), str(temp), 4000, 5000, [], None, str(final))
    worker.failed.connect(failed.append)
    worker.start()
    qtbot.waitUntil(lambda: bool(failed), timeout=15000)
    assert "no video frames" in failed[0] and final.read_bytes() == b"old" and not temp.exists()


def test_shutdown_waits_for_a_running_export(qtbot, editor: Editor, sample_video: Path, tmp_path: Path, monkeypatch) -> None:
    editor.loadFile(str(sample_video))
    _ready(qtbot, editor)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "late.mp4"), "MP4 (*.mp4)"))
    editor.exportCurrent()
    editor.shutdown()
    editor.Player.clear.assert_called()
    assert editor._exporter is None or editor._exporter.isFinished()
    _done(qtbot, editor)
