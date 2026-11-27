"""Storable description of how to recognise an application window."""

import re
from fnmatch import fnmatchcase
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MatchType = Literal["class", "substring", "glob", "regex"]


class Window(BaseModel):
    """A window-matching rule.

    Attributes:
        match_type: How ``pattern`` is applied:
            ``class`` exact (case-insensitive) window class,
            ``substring`` case-insensitive substring of the title,
            ``glob`` shell-style wildcard against title, class or executable,
            ``regex`` ``re.search`` against title, class or executable.
        pattern: The string to detect.
        name: Human readable name for the window/app.
        enabled: Whether this rule triggers detection.
    """

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    match_type: MatchType
    pattern: str = Field(min_length=1)
    name: str = Field(min_length=1)
    enabled: bool = True

    @model_validator(mode="after")
    def _check_regex(self) -> "Window":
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

    def matches(self, title: str = "", wm_class: str = "", executable: str = "") -> bool:
        """Check whether a window's properties satisfy this rule.

        Args:
            title: The window title.
            wm_class: The window class.
            executable: The owning process executable name.

        Returns:
            True if the window matches.
        """
        pattern: str = self.pattern.lower()
        if self.match_type == "class":
            return wm_class.lower() == pattern
        if self.match_type == "substring":
            return pattern in title.lower()
        values: list[str] = [v for v in (title, wm_class, executable) if v]
        if self.match_type == "glob":
            return any(fnmatchcase(v.lower(), pattern) for v in values)
        return any(re.search(self.pattern, v, re.IGNORECASE) for v in values)
