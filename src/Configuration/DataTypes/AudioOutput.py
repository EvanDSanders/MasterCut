"""Audio output rule: game or desktop audio that is recorded from a monitor source."""

from typing import Literal

from src.Configuration.DataTypes.AudioDevice import AudioDevice, SourceKind


class AudioOutput(AudioDevice):
    """Rule for an audio output (what is being played), e.g. game or desktop audio.

    Attributes:
        type: Serialisation tag, always ``Out``.
    """

    SOURCE_KIND = "Out"

    type: Literal["Out"] = "Out"

    @property
    def kind(self) -> SourceKind:
        """Always ``Out``."""
        return "Out"
