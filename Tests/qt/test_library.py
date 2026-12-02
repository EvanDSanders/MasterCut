"""The clip library table: filters, sorting, discovery and opening."""

import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from src.Configuration.Config import Config
from src.Storage.ClipRepository import ClipRepository
from src.UI.Library.Library import Library


def _iso(day: int) -> str:
    return datetime(2026, 3, day, 12, tzinfo=timezone.utc).isoformat()


def _clip(root: Path, name: str, size: int) -> Path:
    path = root / f"{name}.mkv"
    path.write_bytes(b"x" * size)
    return path


@pytest.fixture
def library(qtbot, tmp_path: Path):
    widget = Library()
    qtbot.addWidget(widget)
    repo = ClipRepository(tmp_path / "library.sqlite3")
    files = tmp_path / "files"
    files.mkdir()
    repo.add(_clip(files, "banana", 300), 3.0, [("Alpha", 0, 3000)], _iso(4), "banana")
    repo.add(_clip(files, "Apple", 100), 1.0, [("Beta", 0, 1000)], _iso(5), "Apple")
    repo.add(_clip(files, "cherry", 200), 2.0, [("Alpha", 0, 1000), ("Beta", 1000, 2000)], _iso(6), "cherry")
    widget.repository = repo
    widget.files = files
    widget.reload()
    return widget


def _names(library: Library) -> list[str]:
    return [library.table.item(row, 0).text() for row in range(library.table.rowCount())]


def test_without_a_repository_nothing_happens(qtbot) -> None:
    widget = Library()
    qtbot.addWidget(widget)
    widget.reload()
    widget.refresh()
    assert widget.table.rowCount() == 0


def test_the_table_lists_clips_newest_first(library) -> None:
    assert _names(library) == ["cherry", "Apple", "banana"]
    assert [library.table.horizontalHeaderItem(c).text() for c in range(4)] == ["Clip", "App", "Date", "Length"]
    row = [library.table.item(0, c).text() for c in range(4)]
    assert row[0] == "cherry" and set(row[1].split(",")) == {"Alpha", "Beta"} and row[3] == "2.00 s"
    assert row[2] == datetime.fromisoformat(_iso(6)).astimezone().strftime("%Y-%m-%d %H:%M")
    item = library.table.item(0, 0)
    assert item.data(Qt.ItemDataRole.UserRole).endswith("cherry.mkv") and item.toolTip() == item.data(Qt.ItemDataRole.UserRole)


def test_the_app_combo_lists_apps_and_filters(library) -> None:
    assert [library.App.itemText(i) for i in range(library.App.count())] == ["All apps", "Alpha", "Beta"]
    library.App.setCurrentIndex(library.App.findData("Alpha"))
    assert _names(library) == ["cherry", "banana"]


def test_the_date_filter(library) -> None:
    library.date.setText("2026-03-05")
    assert _names(library) == ["Apple"]
    library.date.setText("1999-01-01")
    assert _names(library) == []
    library.date.setText("")
    assert len(_names(library)) == 3


def test_descending_toggle_reverses_the_time_order(library) -> None:
    library.checkBox.setChecked(False)
    assert _names(library) == ["banana", "Apple", "cherry"]


@pytest.mark.parametrize(
    ("order", "descending", "expected"),
    [
        ("Name", False, ["Apple", "banana", "cherry"]),
        ("Name", True, ["cherry", "banana", "Apple"]),
        ("Length", False, ["Apple", "cherry", "banana"]),
        ("Length", True, ["banana", "cherry", "Apple"]),
        ("Size", False, ["Apple", "cherry", "banana"]),
        ("Size", True, ["banana", "cherry", "Apple"]),
    ],
)
def test_sorting(library, order, descending, expected) -> None:
    library.checkBox.setChecked(descending)
    library.comboBox.setCurrentIndex(library.comboBox.findText(order))
    assert _names(library) == expected


def test_a_clip_whose_file_is_gone_is_marked(library) -> None:
    (library.files / "Apple.mkv").unlink()
    library.refresh()
    assert "Apple (missing)" in _names(library)
    library.comboBox.setCurrentIndex(library.comboBox.findText("Size"))
    assert len(_names(library)) == 3


def test_imported_clips_show_as_imported(library) -> None:
    library.repository.add(_clip(library.files, "outside", 5), 1.0, created=_iso(7), name="outside")
    library.reload()
    assert library.table.item(0, 1).text() == "Imported"


def test_reload_keeps_the_selected_app(library) -> None:
    library.App.setCurrentIndex(library.App.findData("Beta"))
    library.repository.add(_clip(library.files, "newest", 5), 1.0, [("Beta", 0, 1000)], _iso(9), "newest")
    library.reload()
    assert library.App.currentData() == "Beta" and _names(library)[0] == "newest"


def test_double_clicking_a_row_asks_to_open_its_file(library, qtbot) -> None:
    with qtbot.waitSignal(library.openRequested) as signal:
        library.table.cellDoubleClicked.emit(1, 0)
    assert signal.args[0].endswith("Apple.mkv")


def test_indexing_a_bad_path_is_logged_not_raised(library, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        library.indexFile(library.files / "nowhere.mkv")
    assert "Could not index" in caplog.text and len(_names(library)) == 3


def test_indexing_a_file_adds_it(library, sample_video: Path) -> None:
    clip = library.files / "fresh.mkv"
    clip.write_bytes(sample_video.read_bytes())
    library.indexFile(clip)
    assert "fresh" in _names(library)


def test_the_default_repository_lives_in_the_state_folder(qtbot, sample_video: Path, tmp_path: Path) -> None:
    widget = Library()
    qtbot.addWidget(widget)
    clip = tmp_path / "solo.mkv"
    clip.write_bytes(sample_video.read_bytes())
    widget.indexFile(clip)
    assert (tmp_path / "state" / "MasterCut" / "clips.sqlite3").is_file()
    assert _names(widget) == ["solo"]


def _managed_tree(sample_video: Path) -> Path:
    root = Config.getSettings().storage_root / "Clips"
    (root / "Apps" / "Game").mkdir(parents=True)
    (root / "Exports").mkdir(parents=True)
    for target in (root / "Apps" / "Game" / "ClipAAA111.mkv", root / "Exports" / "Clip_mine_BBB.mkv"):
        target.write_bytes(sample_video.read_bytes())
    (root / "Apps" / "Game" / "ClipAAA111.part.mkv").write_bytes(sample_video.read_bytes())
    (root / "Apps" / "Game" / "notes.txt").write_text("hi")
    (root / "Apps" / "Game" / "broken.mkv").write_bytes(b"not media")
    return root


def test_discover_indexes_the_managed_folders_once(qtbot, sample_video: Path, tmp_path: Path, caplog) -> None:
    root = _managed_tree(sample_video)
    widget = Library()
    qtbot.addWidget(widget)
    widget.repository = ClipRepository(tmp_path / "found.sqlite3")
    calls: list[str] = []
    real = widget.repository.index
    widget.repository.index = lambda path, info=None: (calls.append(Path(path).name), real(path, info))[1]
    with caplog.at_level(logging.WARNING):
        widget.discover()
    assert sorted(_names(widget)) == ["ClipAAA111", "Clip_mine_BBB"]
    assert sorted(calls) == ["ClipAAA111.mkv", "Clip_mine_BBB.mkv", "broken.mkv"]
    assert "Could not index" in caplog.text
    calls.clear()
    widget.discover()
    assert calls == ["broken.mkv"]
    changed = root / "Exports" / "Clip_mine_BBB.mkv"
    os.utime(changed, (1_900_000_000, 1_900_000_000))
    calls.clear()
    widget.discover()
    assert "Clip_mine_BBB.mkv" in calls and "ClipAAA111.mkv" not in calls


def test_discover_with_no_clip_folders_is_harmless(qtbot, tmp_path: Path) -> None:
    widget = Library()
    qtbot.addWidget(widget)
    widget.repository = ClipRepository(tmp_path / "empty.sqlite3")
    widget.discover()
    assert widget.table.rowCount() == 0
