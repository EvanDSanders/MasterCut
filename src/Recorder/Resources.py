"""Measure the whole recorder process tree, including encoders and clip export."""
import sys

import psutil


def memory_bytes():
    parent = psutil.Process()
    field = "pss" if sys.platform.startswith("linux") else "uss"
    total = 0
    for child in [parent, *parent.children(recursive=True)]:
        try:
            total += getattr(child.memory_full_info(), field)
        except psutil.NoSuchProcess:
            continue
        except (AttributeError, psutil.AccessDenied):
            # Shared pages can be counted twice on this conservative fallback.
            try:
                total += child.memory_info().rss
            except psutil.NoSuchProcess:
                pass
    return total
