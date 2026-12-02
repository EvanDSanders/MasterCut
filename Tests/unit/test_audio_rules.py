"""Audio device rules: matching against description and node name, kinds and tags."""

import pytest
from pydantic import TypeAdapter, ValidationError

from src.Configuration.Config.Config import AudioRule
from src.Configuration.DataTypes.AudioInput import AudioInput
from src.Configuration.DataTypes.AudioOutput import AudioOutput

NODE = "alsa_input.usb-Blue_Yeti-00.analog-stereo"
DESCRIPTION = "Yeti Stereo Microphone"

MATCHES = [
    ("class", NODE.upper(), True),
    ("class", "alsa_input", False),
    ("class", DESCRIPTION, False),
    ("substring", "yeti stereo", True),
    ("substring", "blue_yeti", False),
    ("glob", "*microphone", True),
    ("glob", "alsa_input.*", True),
    ("glob", "yeti", False),
    ("regex", r"blue_yeti", True),
    ("regex", r"^yeti .*phone$", True),
    ("regex", r"^zzz", False),
]


@pytest.mark.parametrize("cls", [AudioInput, AudioOutput])
@pytest.mark.parametrize(("match_type", "pattern", "expected"), MATCHES)
def test_matches(cls, match_type, pattern, expected) -> None:
    rule = cls(match_type=match_type, pattern=pattern, name="Mic")
    assert rule.matches(DESCRIPTION, NODE) is expected


def test_empty_properties_never_match_glob_or_regex() -> None:
    assert not AudioInput(match_type="glob", pattern="*", name="x").matches()
    assert not AudioInput(match_type="regex", pattern=".*", name="x").matches()


def test_kinds_and_type_tags() -> None:
    assert AudioInput(match_type="class", pattern="a", name="a").kind == "In"
    assert AudioOutput(match_type="class", pattern="a", name="a").kind == "Out"
    assert AudioInput.SOURCE_KIND == "In" and AudioOutput.SOURCE_KIND == "Out"
    assert AudioInput(match_type="class", pattern="a", name="a").type == "In"
    assert AudioOutput(match_type="class", pattern="a", name="a").type == "Out"


def test_discriminated_union_round_trip() -> None:
    adapter = TypeAdapter(list[AudioRule])
    rules = [AudioInput(match_type="glob", pattern="*mic*", name="Mic"), AudioOutput(match_type="class", pattern="x.monitor", name="Desktop")]
    restored = adapter.validate_json(adapter.dump_json(rules))
    assert [type(r) for r in restored] == [AudioInput, AudioOutput]
    assert restored == rules


def test_unknown_type_tag_is_rejected() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(AudioRule).validate_python({"type": "Sideways", "match_type": "class", "pattern": "a", "name": "a"})


@pytest.mark.parametrize("cls", [AudioInput, AudioOutput])
def test_invalid_regex_is_rejected(cls) -> None:
    with pytest.raises(ValidationError):
        cls(match_type="regex", pattern="(", name="Bad")
