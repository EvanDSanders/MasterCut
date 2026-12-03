"""Import a clip in the editor, see it in the library and export with a muted track."""
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from src.Media.Probe import probe
from src.Storage.ClipRepository import ClipRepository
from src.UI.MainWindow import MainWindow


def test_import_library_waveforms_and_muted_track_export(sample_video: Path, tmp_path: Path, hold) -> None:
    app = QApplication.instance()
    source = str(sample_video.resolve())
    library = ClipRepository(tmp_path / "index.sqlite3")
    window = hold(MainWindow())
    window.LibraryWidget.repository = library
    editor = window.EditorWidget
    output = tmp_path / "mic-only.mp4"

    def until(condition):
        deadline = time.monotonic() + 15
        while not condition():
            assert time.monotonic() < deadline, "Editor operation timed out"
            app.processEvents()
            time.sleep(.01)

    try:
        with (patch.object(QFileDialog, "getOpenFileName", return_value=(source, "")),
              patch.object(QMessageBox, "warning") as warning):
            window.expand(window.EditorPanel)
            editor.Import.click()
            assert library.list()[0]["path"] == source
            assert not editor.Export.isEnabled()
            until(editor.Export.isEnabled)
            tracks = editor.AudioTracks.tracks()
            assert [t.displayName for t in tracks] == ["Game", "Mic"]
            assert all(t.data.peakMax.max() > 0 for t in tracks)
            tracks[0].setMuted(True)
            with (patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "MP4 (*.mp4)")),
                  patch.object(QMessageBox, "information") as success):
                editor.Export.click()
                until(lambda: editor._exporter is None)
                success.assert_called_once()
                assert probe(str(output)).audioNames == ["Mix"]
            window.LibraryWidget.table.cellDoubleClicked.emit(0, 0)
            until(editor.Export.isEnabled)
            assert {row["path"] for row in library.list()} == {source, str(output.resolve())}
            assert not warning.called, warning.call_args
    finally:
        editor.shutdown()
