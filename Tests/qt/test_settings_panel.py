"""The Settings panel: saving on every change and the Load / Save buttons."""

import json
from pathlib import Path

import pytest

from src.Configuration.Config import Config, ReadWrite
from src.UI.Settings.Settings import Settings


@pytest.fixture
def panel(qtbot):
    widget = Settings()
    qtbot.addWidget(widget)
    widget.events = []
    widget.settingsChanged.connect(lambda: widget.events.append("changed"))
    widget.configLoaded.connect(lambda: widget.events.append("loaded"))
    return widget


def test_a_change_is_saved_and_announced(panel, tmp_path: Path) -> None:
    panel.Recording.Fps.setCurrentIndex(panel.Recording.Fps.findData(60))
    assert panel.events == ["changed"]
    assert json.loads((tmp_path / "settings.json").read_text())["settings"]["fps"] == 60


def test_a_storage_change_updates_the_estimate(panel) -> None:
    panel.Storage.History.setValue(120)
    assert panel.Storage.Estimate.text() == "about 7.0 GB at 8 Mb/s"
    assert panel.events == ["changed"]


def test_save_button_writes_the_file(panel, tmp_path: Path) -> None:
    Config.getSettings().fps = 60
    panel.Save.click()
    assert json.loads((tmp_path / "settings.json").read_text())["settings"]["fps"] == 60


def test_load_without_a_file_does_nothing(panel) -> None:
    panel.Load.click()
    assert panel.events == []


def test_load_restores_the_file_and_refreshes_the_form(panel) -> None:
    Config.getSettings().fps = 60
    ReadWrite.save()
    Config.getSettings().fps = 30
    panel.Load.click()
    assert panel.events == ["loaded", "changed"]
    assert panel.Recording.Fps.currentData() == 60


def test_load_of_a_broken_file_keeps_the_settings(panel, tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text("{broken")
    panel.Load.click()
    assert panel.events == [] and Config.getSettings().fps == 30


def test_reload_refreshes_both_forms(panel) -> None:
    Config.getSettings().fps = 60
    Config.getSettings().chunk_s = 4
    panel.reload()
    assert panel.Recording.Fps.currentData() == 60 and panel.Storage.Chunk.value() == 4
