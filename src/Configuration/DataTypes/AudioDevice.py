"""Abstract storable description of how to recognise an audio device."""

import re
from abc import abstractmethod
from fnmatch import fnmatchcase
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.Configuration.DataTypes.Window import MatchType

SourceKind = Literal["In", "Out"]
"""``In`` is a capture device (microphone); ``Out`` is what is being played (desktop or game audio)."""


class AudioDevice(BaseModel):
    """An audio-device matching rule. Use ``AudioInput`` or ``AudioOutput``.

    Matching works like ``Window``: the rule is tested against the device's
    description (human readable) and node name (system identifier).

    Attributes:
        match_type: How ``pattern`` is applied:
            ``class`` exact (case-insensitive) node name,
            ``substring`` case-insensitive substring of the description,
            ``glob`` shell-style wildcard against description or node name,
            ``regex`` ``re.search`` against description or node name.
        pattern: The string to detect.
        name: Human readable name for the source. It also names the audio track.
        enabled: Whether this rule is recorded.
        kind: ``In`` or ``Out``. Fixed by the subclass.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    SOURCE_KIND: ClassVar[SourceKind]
    """Kind of device the subclass matches."""

    match_type: MatchType
    pattern: str = Field(min_length=1)
    name: str = Field(min_length=1)
    enabled: bool = True

    @model_validator(mode="after")
    def _check_regex(self) -> "AudioDevice":
        """Reject regex rules whose pattern does not compile.

        Raises:
            ValueError: If ``match_type`` is ``regex`` and the pattern is invalid.
        """
        if self.match_type == "regex":
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError(f"invalid regex {self.pattern!r}: {exc}") from exc
        return self

    @property
    @abstractmethod
    def kind(self) -> SourceKind:
        """``In`` or ``Out``."""

    def matches(self, description: str = "", node_name: str = "") -> bool:
        """Check whether a device's properties satisfy this rule.

        Args:
            description: Human readable device description.
            node_name: System device identifier.

        Returns:
            True if the device matches.
        """
        pattern: str = self.pattern.lower()
        if self.match_type == "class":
            return node_name.lower() == pattern
        if self.match_type == "substring":
            return pattern in description.lower()
        values: list[str] = [v for v in (description, node_name) if v]
        if self.match_type == "glob":
            return any(fnmatchcase(v.lower(), pattern) for v in values)
        return any(re.search(self.pattern, v, re.IGNORECASE) for v in values)
