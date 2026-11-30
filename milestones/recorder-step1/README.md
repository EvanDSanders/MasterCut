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
Use the optional recorder below to capture a matched window.

| Match mode | Windows field | Example arguments |
| --- | --- | --- |
| `class` | Exact Win32 window class | `--match class --target Notepad` |
| `substring` | Part of the window title | `--match substring --target Blender` |
| `glob` | Wildcard over title, class, or executable filename | `--match glob --target "notepad*.exe"` |

All three modes ignore case. If Windows denies access to a process, title and
class matching still work when Windows supplies those fields. Run
`python -m unittest Tests.test_windows_detection` for the mocked Win32 tests or
`python -m Tests.test_detection` for the live focus-switching check.

## Record your first window

Install FFmpeg and ffprobe on PATH. The FFmpeg build needs libx264 and either
gdigrab with hwnd input on Windows or x11grab with window_id on X11.
Use the monitor environment above. No OBS Studio process is needed.

Windows (PowerShell, from the extracted project root):

```powershell
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe -m src.MasterCut --match glob --target "notepad.exe" --record recordings
```

Linux (in an X11 session, after the monitor environment setup):

```sh
.venv/bin/python -m src.MasterCut --target Blender --record recordings
```

Focus the target, type or animate something for ten seconds, then return to
the terminal and press Ctrl+C. Look for the printed path to
`recordings/capture-…/recording.mkv`. Each run gets its own directory.
On failure inspect ffmpeg.log and any partial MKV there. Before a match,
Ctrl+C simply exits. Omitting --record runs the existing focus monitor.

This proof locks onto the first matching native window ID. It requests 30 fps,
H.264, and the window's size padded to even dimensions. Audio is off. It uses
FFmpeg as the replaceable capture process for the first experiment. The plan
prefers libobs for production. Keep test windows visible and use a disposable
scene for overlap, minimize, resize, and GPU-rendering tests. Privacy and usable
frames under these conditions still need verification on both desktops.

## Recorder acceptance on your machine

1. Record a changing marker in a normal window. Open the saved MKV and seek
   to the first and last marker. Repeat in a game.
2. Repeat with two same-title windows showing different markers. After capture
   starts, overlap the source with an unlisted window, minimize, restore, then
   close the source. Document unrelated pixels, stale frames, black frames,
   early termination, or unexpected switching for each case.
3. Check the video and decode to the end, substituting your saved path:

   ```sh
   ffprobe -v error -show_streams -show_format "recording.mkv"
   ffmpeg -v error -xerror -i "recording.mkv" -f null -
   ```

4. Record OS, FFmpeg version, GPU, test app, output dimensions, frame rate and
   results. Compare the same scene with a libobs window source before choosing
   a production backend. A focus pass already establishes which window to use.

Recorder regression checks use generated video and require no Qt or desktop:

```sh
python -m unittest Tests.test_recorder -v
```
