"""Run explicitly on a disposable X11 display: MASTERCUT_TEST_X11=1 python -m unittest Tests.test_x11_desktop."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.environ.get("MASTERCUT_TEST_X11") == "1", "requires a disposable X11 desktop")
class NativeDesktopTests(unittest.TestCase):
    def test_console_replay_restore_and_single_instance(self):
        import signal
        from Xlib import X, XK, Xatom, display
        from Xlib.ext import xtest
        from src.Storage.ClipRepository import ClipRepository
        from Tests.test_desktop_pipeline import pixel_sequence
        d = display.Display()
        self.addCleanup(d.close)
        screen = d.screen()
        w = screen.root.create_window(10, 10, 200, 140, 0, screen.root_depth, X.InputOutput, X.CopyFromParent,
                                      background_pixel=0xff0000)
        w.set_wm_class("ConsoleGame", "ConsoleGame")
        w.set_wm_name("Console game")
        w.map()
        screen.root.change_property(d.intern_atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW, 32, [w.id])
        d.sync()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = dict(os.environ, XDG_STATE_HOME=str(root/"state"), PYTHONIOENCODING="utf-8")
            command = [sys.executable, "-m", "src.MasterCut", "--replay", str(root/"capture"),
                       "--match", "class", "--target", "ConsoleGame"]
            log = root/"output.txt"
            with log.open("wb") as out:
                proc = subprocess.Popen(command, env=env, stdout=out, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL)
            def wait_for(value, offset=0):
                deadline = time.monotonic()+18
                while time.monotonic() < deadline and proc.poll() is None:
                    report = log.read_text(encoding="utf-8", errors="replace")
                    if value in report[offset:]:
                        return len(report)
                    time.sleep(.05)
                self.fail(log.read_text(encoding="utf-8", errors="replace"))
            try:
                after = wait_for("Buffering")
                other = subprocess.run(command, env=env, capture_output=True, timeout=8)
                self.assertNotEqual(other.returncode, 0)
                self.assertIn(b"Another MasterCut", other.stderr)
                w.unmap()
                d.sync()
                after = wait_for("Waiting for a tracked window", after)
                w.configure(width=330, height=180)
                w.map()
                d.sync()
                wait_for("Buffering", after)
                for typ, keys in ((X.KeyPress, ("Control_L", "Alt_L", "s")),
                                  (X.KeyRelease, ("s", "Alt_L", "Control_L"))):
                    for key in keys:
                        xtest.fake_input(d, typ, d.keysym_to_keycode(XK.string_to_keysym(key)))
                d.sync()
                wait_for("Saved ")
                proc.send_signal(signal.SIGINT)
                self.assertEqual(proc.wait(timeout=15), 0, log.read_text())
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            repo = ClipRepository(root/"state/MasterCut/clips.sqlite3")
            clip, = repo.list("ConsoleGame")
            self.assertEqual(Path(clip["path"]).parent, root/"capture/clips")
            pixels = pixel_sequence(clip["path"])
            self.assertTrue(pixels and all(r>g+40 and r>b+40 for r,g,b in pixels))

    def test_actual_windows_occlusion_hotkey_tray_action_and_editor(self):
        # The headless detection suite may already own a QCoreApplication.
        subprocess.run([sys.executable, "-m", "Tests.test_x11_desktop", "desktop"],
                       check=True, timeout=100)

    def desktop(self):
        from Xlib import X, XK, Xatom, display
        from Xlib.ext import xtest
        from PySide6.QtWidgets import QApplication
        from src.Configuration.Config import Config
        from src.Configuration.Config.Profile import Profile
        from src.Configuration.DataTypes.Window import Window
        from src.Platforms import create_detector
        from src.Platforms.Displays import displays
        from src.Platforms.Shortcut import Shortcut
        from src.Storage.ClipRepository import ClipRepository
        from src.UI.Desktop import DesktopWindow
        from Tests.test_desktop_pipeline import pixel_sequence
        from src.Media.Export import probe
        from PySide6.QtMultimedia import QMediaPlayer

        qt = QApplication.instance() or QApplication([])
        qt.setQuitOnLastWindowClosed(False)
        d = display.Display()
        self.addCleanup(d.close)
        s = d.screen()
        prop = d.intern_atom("_NET_ACTIVE_WINDOW")

        def client(name, color):
            w = s.root.create_window(20, 25, 240, 144, 0, s.root_depth, X.InputOutput, X.CopyFromParent,
                                     background_pixel=color)
            w.set_wm_class(name, name)
            w.set_wm_name(name)
            w.map()
            d.sync()
            return w

        a, b, private = [client(name, color) for name, color in
                         (("GameA", 0xff0000), ("GameB", 0x0000ff), ("Unlisted", 0x00ff00))]
        def focus(w):
            w.configure(stack_mode=X.Above)
            w.set_input_focus(X.RevertToParent, X.CurrentTime)
            s.root.change_property(prop, Xatom.WINDOW, 32, [w.id])
            d.sync()

        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            rules = [Window(match_type="class", pattern=k, name=k) for k in ("GameA", "GameB")]
            profile = Profile(cache_root=path/"cache", media_root=path/"media")
            with patch.dict(Config.CONFIG, {"profile": profile, "windows": rules}):
                repo = ClipRepository(path/"state/index.sqlite3")
                detector = create_detector()
                ui = DesktopWindow(detector, repo)
                ui.show()
                def until(predicate, timeout=12):
                    start = time.monotonic()
                    while not predicate():
                        qt.processEvents()
                        if time.monotonic()-start > timeout:
                            self.fail(f"Timed out: {ui.state}, {ui.statusBar().currentMessage()}")
                        time.sleep(.015)
                try:
                    focus(private)
                    detector.start()
                    qt.processEvents()
                    self.assertTrue({"GameA", "GameB", "Unlisted"} <= {w.title for w in detector.runningWindows()})
                    self.assertEqual(displays()[0][1][2:], (s.width_in_pixels, s.height_in_pixels))
                    self.assertIsNotNone(ui.switch)
                    with self.assertRaises(RuntimeError):
                        Shortcut(ui.switch.label, lambda: None)
                    ui.pushButton_2.click()
                    until(lambda: ui.state.mode=="replay")
                    self.assertEqual(ui.state.end, 0)
                    focus(a)
                    until(lambda: ui.state.end >= 15)
                    focus(private)  # Completely covers the red game at the same coordinates.
                    before = ui.state.end
                    until(lambda: ui.state.end >= before+18)
                    self.assertIn("GameA", ui.state.label)
                    focus(b)
                    until(lambda: "GameB" in ui.state.label)
                    before = ui.state.end
                    until(lambda: ui.state.end >= before+20)
                    for typ, keys in ((X.KeyPress, ("Control_L", "Alt_L", "s")),
                                      (X.KeyRelease, ("s", "Alt_L", "Control_L"))):
                        for key in keys:
                            xtest.fake_input(d, typ, d.keysym_to_keycode(XK.string_to_keysym(key)))
                    d.sync()
                    until(lambda: len(repo.list("GameA")) == 1)
                    ui.tray_save.trigger()  # Same action used when the main window is hidden.
                    until(lambda: len(repo.list("GameA")) == 2)
                    ui.pushButton_2.click()
                    until(lambda: ui.state.mode=="idle")
                    clips = repo.list("GameB")
                    self.assertEqual(len(clips), 2)
                    for clip in clips:
                        pixels = pixel_sequence(clip["path"])
                        red = [i for i,(r,g,b) in enumerate(pixels) if r>g+70 and r>b+70]
                        blue = [i for i,(r,g,b) in enumerate(pixels) if b>r+70 and b>g+70]
                        self.assertGreaterEqual(len(red), 33)
                        self.assertGreaterEqual(len(blue), 10)
                        self.assertLess(max(red), min(blue))
                        self.assertEqual(len(red)+len(blue), len(pixels), "Unexpected pixels from another window")
                    ui.LibraryWidget.openRequested.emit(clips[0]["path"])
                    editor = ui.EditorWidget
                    until(lambda: editor.player.mediaStatus() in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia))
                    editor.track.play.click()
                    until(lambda: editor.player.position() >= 120)
                    editor.player.pause()
                    editor.track.start.setValue(.1)
                    editor.track.end.setValue(.6)
                    editor.start_export(path/"trim.mp4")
                    until(lambda: editor.future is None)
                    self.assertAlmostEqual(probe(path/"trim.mp4").duration, .5, delta=1/30)
                    # Manual display capture should include the intentionally visible green window.
                    focus(private)
                    ui.controller.send("manual", profile, displays()[0])
                    until(lambda: ui.state.mode == "manual" and ui.state.end > 12)
                    ui.tray_pause.trigger()
                    until(lambda: ui.state.paused)
                    focus(a)
                    paused_frame = ui.state.end
                    until(lambda: detector.focusedWindow is not None and detector.focusedWindow.id == a.id)
                    self.assertEqual(ui.state.end, paused_frame)
                    focus(private)
                    ui.tray_pause.trigger()
                    until(lambda: ui.state.end >= paused_frame + 10)
                    ui.tray_desktop.trigger()
                    until(lambda: ui.state.mode == "idle")
                    manual = repo.list(displays()[0][0])
                    self.assertEqual(len(manual), 1)
                    self.assertTrue(all(g>r+40 and g>b+40 for r,g,b in
                                        self._desktop_marker(manual[0]["path"])))
                finally:
                    detector.stop()
                    ui.shutdown()
                    ui.hide()
                    ui.deleteLater()
                    qt.processEvents()

    @staticmethod
    def _desktop_marker(path):
        import subprocess
        output = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf",
                                          "crop=8:8:100:100,scale=1:1", "-an", "-threads", "1",
                                          "-pix_fmt", "rgb24", "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
        return [tuple(output[n:n+3]) for n in range(0,len(output),3)]


if __name__ == "__main__":
    if sys.argv[1:] == ["desktop"]:
        NativeDesktopTests().desktop()
    else:
        unittest.main()
