"""Window matching rule: every match type against title, class and executable."""

import pytest
from pydantic import ValidationError

from src.Configuration.DataTypes.Window import Window

MATCHES = [
    # class: exact, case-insensitive, class only
    ("class", "Konsole", dict(wm_class="konsole"), True),
    ("class", "konsole", dict(wm_class="KONSOLE"), True),
    ("class", "konsole", dict(wm_class="konsole2"), False),
    ("class", "konsole", dict(title="konsole", executable="konsole"), False),
    # substring: title only, case-insensitive
    ("substring", "blend", dict(title="Untitled - Blender 4.2"), True),
    ("substring", "blender", dict(wm_class="blender", executable="blender"), False),
    ("substring", "xyz", dict(title="Untitled"), False),
    # glob: whole value, any of title / class / executable
    ("glob", "*.exe", dict(executable="Game.EXE"), True),
    ("glob", "my *", dict(title="My Game"), True),
    ("glob", "gam?", dict(wm_class="Game"), True),
    ("glob", "game", dict(title="my game"), False),
    ("glob", "*", dict(), False),
    # regex: re.search, case-insensitive, any of the three
    ("regex", r"^firefox(-esr)?$", dict(wm_class="Firefox-ESR"), True),
    ("regex", "game", dict(title="My Game"), True),
    ("regex", r"^game$", dict(title="My Game", executable="game"), True),
    ("regex", r"^game$", dict(title="My Game"), False),
]


@pytest.mark.parametrize(("match_type", "pattern", "properties", "expected"), MATCHES)
def test_matches(match_type, pattern, properties, expected) -> None:
    rule = Window(match_type=match_type, pattern=pattern, name="Rule")
    assert rule.matches(**properties) is expected


def test_enabled_defaults_to_true() -> None:
    assert Window(match_type="class", pattern="a", name="A").enabled is True


@pytest.mark.parametrize(
    "fields",
    [
        dict(match_type="regex", pattern="[", name="Bad"),
        dict(match_type="class", pattern="", name="Empty pattern"),
        dict(match_type="class", pattern="a", name=""),
        dict(match_type="fuzzy", pattern="a", name="Unknown type"),
        dict(match_type="class", pattern=1, name="Not a string"),
        dict(match_type="class", pattern="a", name="Extra", surprise=True),
    ],
)
def test_invalid_rules_are_rejected(fields) -> None:
    with pytest.raises(ValidationError):
        Window(**fields)


def test_invalid_regex_assignment_raises() -> None:
    """Characterisation: pydantic raises but has already stored the bad value (why the editor rows use ``__dict__.update``)."""
    rule = Window(match_type="regex", pattern="ok", name="R")
    with pytest.raises(ValidationError):
        rule.pattern = "("


def test_json_round_trip() -> None:
    rule = Window(match_type="glob", pattern="*.exe", name="Game", enabled=False)
    assert Window.model_validate_json(rule.model_dump_json()) == rule
