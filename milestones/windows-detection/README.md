# MasterCut
A Windows and Linux video clipping app.

## Run the focus monitor

From the repository root on Windows, run these PowerShell commands.

```powershell
py -m venv .venv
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
This milestone detects focus. Video capture and clip export are still planned.

| Match mode | Windows field | Example arguments |
| --- | --- | --- |
| `class` | Exact Win32 window class | `--match class --target Notepad` |
| `substring` | Part of the window title | `--match substring --target Blender` |
| `glob` | Wildcard over title, class, or executable filename | `--match glob --target "notepad*.exe"` |

All three modes ignore case. If Windows denies access to a process, title and
class matching still work when Windows supplies those fields. Run
`python -m unittest Tests.test_windows_detection` for the mocked Win32 tests or
`python -m Tests.test_detection` for the live focus-switching check.
