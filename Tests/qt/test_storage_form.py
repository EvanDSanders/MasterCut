"""The Storage form: video folder, history and chunk length."""

from pathlib import Path

import pytest
from PySide6.QtWidgets import QFileDialog, QToolTip

from src.Configuration.Config import Config
from src.UI.Settings.Storage import Storage


@pytest.fixture
def form(qtbot):
    widget = Storage()
    qtbot.addWidget(widget)
    widget.seen = []
    widget.changed.connect(lambda: widget.seen.append(1))
    return widget


def test_shows_the_current_settings(form) -> None:
    settings = Config.getSettings()
    assert form.Root.text() == str(settings.storage_root)
    assert (form.History.value(), form.Chunk.value()) == (60, 2)
    assert form.Estimate.text() == "about 3.5 GB at 8 Mb/s"


def test_the_estimate_follows_bitrate_and_history(form) -> None:
    Config.getSettings().bitrate_mbps = 12
    form.History.setValue(120)
    assert form.Estimate.text() == "about 10.5 GB at 12 Mb/s"


def test_history_is_entered_in_minutes_and_stored_in_seconds(form) -> None:
    form.History.setValue(10)
    assert Config.getSettings().history_s == 600 and form.seen == [1]
    assert (form.History.minimum(), form.History.maximum()) == (1, 120)


def test_chunk_length(form) -> None:
    form.Chunk.setValue(4)
    assert Config.getSettings().chunk_s == 4 and form.seen == [1]


def test_a_new_folder_is_created_and_stored(form, tmp_path: Path) -> None:
    target = tmp_path / "videos" / "deeper"
    form.Root.setText(str(target))
    form.Root.editingFinished.emit()
    assert target.is_dir() and Config.getSettings().storage_root == target and form.seen == [1]


def test_a_folder_that_cannot_be_created_is_refused(form, monkeypatch, tmp_path: Path) -> None:
    before = Config.getSettings().storage_root
    tips = []
    monkeypatch.setattr(QToolTip, "showText", lambda *args: tips.append(args[1]))

    def refuse(self, *args, **kwargs):
        raise PermissionError("read-only file system")

    monkeypatch.setattr(Path, "mkdir", refuse)
    form.Root.setText(str(tmp_path / "blocked"))
    form.Root.editingFinished.emit()
    assert Config.getSettings().storage_root == before and form.Root.text() == str(before)
    assert tips and "read-only" in tips[0] and form.seen == []


def test_browse_applies_the_chosen_folder(form, monkeypatch, tmp_path: Path) -> None:
    chosen = tmp_path / "picked"
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(chosen))
    form.Browse.click()
    assert Config.getSettings().storage_root == chosen and chosen.is_dir()


def test_cancelled_browse_changes_nothing(form, monkeypatch) -> None:
    before = Config.getSettings().storage_root
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: "")
    form.Browse.click()
    assert Config.getSettings().storage_root == before and form.seen == []


def test_a_value_the_model_rejects_is_reverted(form) -> None:
    form._apply("chunk_s", 9)
    assert Config.getSettings().chunk_s == 2 and form.Chunk.value() == 2 and form.seen == []


def test_reload_is_silent(form) -> None:
    Config.getSettings().chunk_s = 5
    form.reload()
    assert form.Chunk.value() == 5 and form.seen == []
