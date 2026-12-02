"""A second process that owns the single-instance lock. Usage: ``python instance_server.py <name>``.

Prints ``ready`` once it owns the lock, ``open`` when asked to show its window and ``quit`` when asked to quit.
"""

import sys

from PySide6.QtCore import QCoreApplication

from src.SingleInstance import SingleInstance

app = QCoreApplication([])
instance = SingleInstance(sys.argv[1])
if not instance.acquire():
    print("busy", flush=True)
    sys.exit(2)
instance.openRequested.connect(lambda: print("open", flush=True))
instance.quitRequested.connect(lambda: (print("quit", flush=True), app.quit()))
print("ready", flush=True)
sys.exit(app.exec())
