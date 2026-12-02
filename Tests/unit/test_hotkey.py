"""Hotkey registration with a stand-in for pynput."""

import sys
import types

import pytest

from src.System.Hotkey import Hotkey


class FakeListener:
    created: list["FakeListener"] = []
    starts = True

    def __init__(self, mapping) -> None:
        self.mapping = mapping
        self.running = False
        self.stopped = False
        FakeListener.created.append(self)

    def start(self) -> None:
        self.running = FakeListener.starts

    def wait(self) -> None:
        pass

    def stop(self) -> None:
        self.running = False
        self.stopped = True


@pytest.fixture
def pynput(monkeypatch):
    FakeListener.created = []
    FakeListener.starts = True

    def parse(text: str):
        if "bad" in text:
            raise ValueError(f"unrecognised key in {text}")

    keyboard = types.ModuleType("pynput.keyboard")
    keyboard.HotKey = types.SimpleNamespace(parse=parse)
    keyboard.GlobalHotKeys = FakeListener
    package = types.ModuleType("pynput")
    package.keyboard = keyboard
    monkeypatch.setitem(sys.modules, "pynput", package)
    monkeypatch.setitem(sys.modules, "pynput.keyboard", keyboard)
    return FakeListener


def test_registering_starts_a_listener_and_the_callback_emits(pynput) -> None:
    hotkey = Hotkey()
    fired: list[int] = []
    hotkey.triggered.connect(lambda: fired.append(1))
    assert hotkey.register("<ctrl>+<alt>+c") is None
    assert hotkey.current == "<ctrl>+<alt>+c"
    (listener,) = pynput.created
    assert listener.running and list(listener.mapping) == ["<ctrl>+<alt>+c"]
    listener.mapping["<ctrl>+<alt>+c"]()
    assert fired == [1]


def test_registering_the_same_hotkey_again_does_nothing(pynput) -> None:
    hotkey = Hotkey()
    hotkey.register("<ctrl>+x")
    assert hotkey.register("<ctrl>+x") is None
    assert len(pynput.created) == 1


def test_a_new_hotkey_replaces_and_stops_the_old_listener(pynput) -> None:
    hotkey = Hotkey()
    hotkey.register("<ctrl>+x")
    assert hotkey.register("<ctrl>+y") is None
    old, new = pynput.created
    assert old.stopped and new.running and hotkey.current == "<ctrl>+y"


def test_an_invalid_hotkey_keeps_the_previous_one(pynput) -> None:
    hotkey = Hotkey()
    hotkey.register("<ctrl>+x")
    message = hotkey.register("<bad>+y")
    assert message is not None and "<bad>+y" in message and "Could not register" in message
    assert hotkey.current == "<ctrl>+x" and pynput.created[0].running and len(pynput.created) == 1


def test_a_listener_that_does_not_start_is_an_error_and_is_not_kept(pynput) -> None:
    hotkey = Hotkey()
    pynput.starts = False
    message = hotkey.register("<ctrl>+x")
    assert message is not None and "did not start" in message
    assert hotkey.current == ""


def test_unregister_stops_the_listener_and_is_safe_to_repeat(pynput) -> None:
    hotkey = Hotkey()
    hotkey.unregister()
    hotkey.register("<ctrl>+x")
    hotkey.unregister()
    hotkey.unregister()
    assert pynput.created[0].stopped and hotkey.current == ""
    assert hotkey.register("<ctrl>+x") is None and len(pynput.created) == 2
