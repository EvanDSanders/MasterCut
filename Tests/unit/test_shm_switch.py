"""The environment switch that forces socket capture."""

import os
from unittest.mock import patch

from src.Platforms.LinuxX11.Shm import ShmReader


def test_disabled_by_environment() -> None:
    """The diagnostic override avoids loading native SHM libraries."""
    with patch.dict(os.environ, {"MASTERCUT_NO_SHM": "1"}):
        assert ShmReader.create() is None
