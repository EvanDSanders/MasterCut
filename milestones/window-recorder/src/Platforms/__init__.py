import os
import sys


def create_detector(windows=None, parent=None):
    """Construct the detector for this desktop without importing other backends."""
    if sys.platform == "win32":
        from src.Platforms.Windows.Detection import WindowsDetection
        return WindowsDetection(windows, parent)
    if sys.platform.startswith("linux"):
        if not os.environ.get("DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
            raise RuntimeError("MasterCut needs an X11 desktop session on Linux.")
        from src.Platforms.LinuxX11.Detection import X11Detection
        return X11Detection(windows, parent)
    raise RuntimeError("MasterCut supports Windows and Linux X11.")
