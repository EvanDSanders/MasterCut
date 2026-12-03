# MasterCut
A Windows and Linux video clipping app. It keeps a rolling buffer of the game you are playing and saves the moment that just happened as a clip.

Linux/X11 and Windows share the recorder controls, clip format and PyAV editor. Windows uses Windows Graphics Capture for an individual game, WASAPI for audio and a separate display source for manual desktop capture. The Windows backend has automated media and integration tests. Live game and audio qualification requires a physical Windows machine.

## What it does
- **Records the right window.** Add games on the Configure tab by window class, title, glob or regex. Every open match lights up yellow; the one you focused most recently is recorded and lights up red. Other windows never replace it.
- **Keeps a rolling MKV buffer** in `<video folder>/Buffer/`, deleting chunks older than the history length.
- **Takes clips** from the button, the tray or a global hotkey. After the clip delay, the last clip-duration of chunks is joined into `Clips/Apps/<game>/Clip<ID>.mkv`.
- **Records audio on fixed tracks:** Game Audio (the recorded app's own sound), then one track per audio rule. Devices that come and go never shift tracks. Matching devices light up orange.
- **Stores clip information** in the file (time, length, game, other detected games, audio device connections, ...).
- **Edits:** trim, per-track volume and mute, Save (replace) or Save New (`Clips/Exports/Clip_<name>_<ID>.<format>`). Tracks that never had a device are hidden; sections without a device are hatched red.
  Export and Save New mix all unmuted tracks into one stereo stream matching preview playback; Save keeps separate tracks for further editing. Middle-click a track to mute it. Double-middle-click toggles boost mode, allowing wheel/drag adjustments up to 300%; disabling boost clamps all its segments to 100%. Saturation follows the active volume range. Boosted or summed audio is clipped safely if it exceeds the output range.
- **Records the desktop** (the display under the mouse) or a window or display you pick.

## Run on Windows

Use 64-bit Python 3.12 or 3.13 and an FFmpeg build with `ffmpeg.exe` on PATH. PyAV supplies the codec libraries for editing and Windows buffer encoding. The shared clip saver invokes the FFmpeg command to join completed chunks. Process-isolated audio needs Windows build 20348 or later.

Open PowerShell in the folder containing `run.bat`. The launcher creates a virtual environment using `python` and installs the Windows dependencies. Check the installation and then open the app.

```powershell
.\run.bat --doctor
.\run.bat
```

1. In **Configure Apps**, add a **Glob** rule for your game's executable. Enable the rule and tick **MasterCut Enabled**.
2. Focus the game and wait at least 35 seconds. Press **Ctrl+Alt+C** for the default 30-second clip, or use **Take Clip**. Settings lets you change the hotkey and history length.
3. In **Library**, double-click the clip. Drag the trim handles, mute any unwanted tracks, and use **Save New** or **Export**. **Save** asks for confirmation before replacing a clip inside the managed Clips folder.
4. For a game audio check, play a distinct sound in another app while recording the game. Add a microphone on its own input rule. Export each track separately and listen to it.

To test window capture first, close the main app and run `.\run.bat --check-window`. It opens two test windows and checks that the target redraws under a covering window. Then test your actual game with motion, minimize/restore and its usual fullscreen mode. To repeat the focus-only check, run `.\run.bat --match glob --target "notepad.exe"`.

## Run on Linux/X11

Use Python 3.12, FFmpeg on PATH, an X11 session and PipeWire or PulseAudio with `pactl` and `parec`. Install the requirements and launch from the repository root.

```sh
python3 -m pip install -r requirements.txt
./run.sh
```

## Develop
```
src/UI/Compile.sh                 # after editing any Designer/*.ui
```

### Tests

```sh
python3 -m pip install -r requirements-dev.txt   # pytest, pytest-qt, pytest-cov, coverage
xvfb-run -a python3 -m pytest                    # everything except the slow real-time tests
python3 -m pytest Tests/unit Tests/qt            # no X server needed (Qt runs offscreen)
python3 -m pytest -m slow                        # A/V sync stall test, about 20 s of real time
python3 -m pytest --cov --cov-report=term-missing
```

Tests live in `Tests/unit`, `Tests/qt` (headless Qt), `Tests/integration` (real ffmpeg),
`Tests/x11` (needs an X server), `Tests/xvfb` (starts its own private Xvfb), `Tests/windows` (Windows backend, mocked, runs anywhere) and
`Tests/slow`. ffmpeg must be on PATH. See `TestPlan.md` for the strategy and `Tests/tools/function_coverage.py`
for the function and module coverage gate used in CI (`.github/workflows/tests.yml`).

### Capture performance and fallback

X11 window and display capture prefer MIT-SHM shared memory (system `libX11`
and `libXext`). If unavailable or rejected, capture automatically uses the
original X socket reads. Window capture still uses XComposite in either mode;
fallback never substitutes desktop capture for a window.

For diagnostics, force socket reads with `MASTERCUT_NO_SHM=1 ./run.sh`.
Shared segments are recreated on resize and released when capture ends.
Frames are scaled and converted to YUV420 before entering ffmpeg, reducing pipe
traffic. Actual capture rate depends on hardware; encoded FPS may include
duplicated frames and is not a measure of unique captured frames.
Windows stores settings under `%APPDATA%\MasterCut` and the clip index under `%LOCALAPPDATA%\MasterCut\State`. Linux stores settings under `~/.config/MasterCut` and the index under the XDG state directory. See `structure.md` for the code layout and `MasterCut-Plan.md` for the plan.
