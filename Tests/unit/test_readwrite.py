"""Saving and loading the configuration file."""

import json
import os
import sys
import types
from pathlib import Path

import pytest

from src.Configuration.Config import Config, ReadWrite
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput
from src.Configuration.DataTypes.Window import Window


def _fill() -> None:
    Config.CONFIG["windows"] = [Window(match_type="glob", pattern="*.exe", name="Game", enabled=False)]
    Config.CONFIG["audio"] = [
        AudioInput(match_type="substring", pattern="yeti", name="Mic"),
        AudioOutput(match_type="class", pattern="x.monitor", name="Desktop"),
    ]
    Config.getSettings().fps = 60


def test_round_trip_keeps_rules_types_and_settings(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    _fill()
    saved = (list(Config.getWindows()), list(Config.getAudioDevices()), Config.getSettings().model_copy())
    assert ReadWrite.save(path) is True
    Config.CONFIG.update(windows=[], audio=[])
    Config.getSettings().fps = 30
    assert ReadWrite.load(path) is True
    assert Config.getWindows() == saved[0]
    assert Config.getAudioDevices() == saved[1]
    assert [type(d) for d in Config.getAudioDevices()] == [AudioInput, AudioOutput]
    assert Config.getSettings() == saved[2]


def test_save_creates_missing_folders_and_leaves_no_temp_file(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "er" / "settings.json"
    assert ReadWrite.save(path) is True
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == Config.CONFIG_VERSION
    assert [p.name for p in path.parent.iterdir()] == ["settings.json"]


def test_failed_save_keeps_the_previous_file(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "settings.json"
    ReadWrite.save(path)
    before = path.read_text(encoding="utf-8")
    Config.getSettings().fps = 60

    def fail(*_args) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    assert ReadWrite.save(path) is False
    assert path.read_text(encoding="utf-8") == before
    assert not path.with_name("settings.json.tmp").exists()


@pytest.mark.xfail(
    sys.platform != "win32",
    strict=True,
    raises=NotADirectoryError,
    reason="BUG: save() cleans up its temp file inside the except block, and that unlink raises when the parent is a file",
)
def test_save_into_an_impossible_folder_returns_false(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert ReadWrite.save(blocker / "settings.json") is False


def test_load_of_a_missing_file_changes_nothing(tmp_path: Path) -> None:
    _fill()
    assert ReadWrite.load(tmp_path / "nope.json") is False
    assert len(Config.getWindows()) == 1


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        json.dumps({"version": 99}),
        json.dumps({"windows": [{"match_type": "regex", "pattern": "(", "name": "Bad"}]}),
        json.dumps({"audio": [{"type": "Sideways", "match_type": "class", "pattern": "a", "name": "a"}]}),
        json.dumps({"settings": {"fps": 24}}),
    ],
)
def test_bad_file_is_quarantined_and_config_kept(tmp_path: Path, content: str) -> None:
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    _fill()
    assert ReadWrite.load(path) is False
    assert not path.exists()
    assert path.with_name("settings.json.bad").read_text(encoding="utf-8") == content
    assert Config.getWindows()[0].name == "Game"
    assert Config.getSettings().fps == 60


def test_partial_file_fills_defaults_and_ignores_unknown_keys(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"settings": {"fps": 60}, "future": 1}), encoding="utf-8")
    assert ReadWrite.load(path) is True
    assert Config.getSettings().fps == 60
    assert Config.getWindows() == [] and Config.getAudioDevices() == []


def test_config_path_on_linux(isolated_config, monkeypatch, tmp_path: Path) -> None:
    real = isolated_config["getConfigPath"]
    monkeypatch.setattr(ReadWrite, "sys", types.SimpleNamespace(platform="linux"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert real() == tmp_path / "xdg" / "MasterCut" / "settings.json"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert real() == Path.home() / ".config" / "MasterCut" / "settings.json"


def test_config_path_on_windows(isolated_config, monkeypatch, tmp_path: Path) -> None:
    real = isolated_config["getConfigPath"]
    monkeypatch.setattr(ReadWrite, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert real() == tmp_path / "roaming" / "MasterCut" / "settings.json"
    monkeypatch.delenv("APPDATA")
    assert real() == Path.home() / "AppData" / "Roaming" / "MasterCut" / "settings.json"
