# MasterCut
A Windows and Linux video clipping app.

## Run the focus monitor

From the repository root on Windows, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-monitor.txt
.\.venv\Scripts\python.exe -m src.MasterCut --match glob --target "notepad.exe"
```

Open Notepad and switch between it and another window. The monitor prints the
foreground title, class, and executable, plus an entered or left message when
the target match changes. Windows samples the foreground window every 250 ms.
Press Ctrl+C in the terminal to quit.

On a Linux X11 desktop, run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-monitor.txt
.venv/bin/python -m src.MasterCut --target Blender
```

Omit the arguments to discover a target's class, title, or executable.
Windows recording is available with the additional requirements below.

| Match mode | Windows field | Example arguments |
| --- | --- | --- |
| `class` | Exact Win32 window class | `--match class --target Notepad` |
| `substring` | Part of the window title | `--match substring --target Blender` |
| `glob` | Wildcard over title, class, or executable filename | `--match glob --target "notepad*.exe"` |

All three modes ignore case. If Windows denies access to a process, title and
class matching still work when Windows supplies those fields. Run
`python -m unittest Tests.test_windows_detection` for the mocked Win32 tests or
`python -m Tests.test_detection` for the live focus-switching check.

## Record one window on Windows

From the extracted project folder, use 64-bit Python and PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.MasterCut --match glob --target "notepad.exe" --record
```

Open a single Notepad window. Wait for the terminal to print **Recording to**,
type a line, switch to another application, return to Notepad and type another
line. Press Ctrl+C in the terminal and wait for **Saved**. Open the printed file
under `Recordings` to verify that both edits appear and the other app is absent.
Use `--record "Recordings/demo.mkv"` for a specific filename. Existing recordings
are protected. Close or rename windows with identical titles before recording;
OBS identifies a capture target using its window title, class and executable.
Keep the target open and restored until you finish.

This recorder uses libobs directly. It records a 1280×720, 30 fps H.264 picture
with a silent audio track. The capture is selected once. Focus changes are
reported in the terminal while recording continues. A nonempty partial file is
retained if finalization fails. The rolling buffer and hotkey are later features.
