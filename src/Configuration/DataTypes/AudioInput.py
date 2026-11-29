"""Audio input rule: a capture device such as a microphone."""

from typing import Literal

from src.Configuration.DataTypes.AudioDevice import AudioDevice, SourceKind


class AudioInput(AudioDevice):
    """Rule for an audio input, e.g. a microphone.

    Attributes:
        type: Serialisation tag, always ``In``.
    """

    SOURCE_KIND = "In"

    type: Literal["In"] = "In"

    @property
    def kind(self) -> SourceKind:
        """Always ``In``."""
        return "In"
