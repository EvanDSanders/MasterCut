# MasterCut desktop preview

MasterCut keeps recent gameplay in a rolling buffer and saves the interval ending when you press a shortcut. Start with the desktop app to choose tracked windows, record a display, browse clips, preview footage and export an MP4. Capture starts when you choose **Arm replay** or **Record display**.

This source snapshot combines GitHub `main` at `b95a7ff` with the supplied Windows detection, game capture and audio-pipe recorder. The default recorder uses FFmpeg. The optional Windows libobs comparison is available separately. [Progress and remaining acceptance tests](PROGRESS.md) · [Engineering plan](MasterCut-Plan.md)

## Run on Windows

1. Extract the entire ZIP into a **new** folder. Open PowerShell in the inner `MasterCut` folder containing `run.bat`.
2. Use 64-bit Python 3.12 or 3.13. If `python --version` reports 3.13.6, that installation is suitable. Install a Windows FFmpeg build and add its `bin` folder containing `ffmpeg.exe` and `ffprobe.exe` to PATH. Open a new PowerShell after changing PATH. [FFmpeg downloads](https://ffmpeg.org/download.html)
3. Run the prerequisite check, then launch the desktop. The launcher creates a local virtual environment using `python` and installs the dependencies.

```powershell
.\run.bat --doctor
.\run.bat
```

The desktop binds Windows Graphics Capture to the detector's window handle. The FFmpeg build needs `gfxcapture` with an `hwnd` option, plus the `libx264` and AAC encoders. If the check fails, run `ffmpeg -hide_banner -h filter=gfxcapture` to see the options in the exact build on PATH. [FFmpeg filter documentation](https://ffmpeg.org/ffmpeg-filters.html#gfxcapture)

## Make your first game clip

1. Open **Configure Apps**. Choose **Glob**, enter the game's executable such as `ROB RUN.exe`, and click **Add**. You can also choose **Find running apps** and select a listed window, or use **Browse** for an executable. Leave the rule enabled. **Esc** returns to the main screen.
2. In **Settings**, leave playback audio **Off** for a first video test. The defaults are 720p30, 60 minutes of history, and 30 seconds per clip. Click **Save** if you change a setting. New capture settings take effect the next time you arm.
3. Click **Arm replay** and focus the game. Wait for **Buffering** and the game's name. Move for 35 seconds. Press **Ctrl+Alt+S**, perform a different visible action and press it again about two seconds later. On a cold buffer the shortcut saves the available footage.
4. Open **Library** and double-click a clip. In **Clip Editor**, play or seek, set **In** and **Out**, select the audio tracks and choose **Export MP4**. Select a new filename. Play the exported file and compare the end markers of the two original MKVs.

**Test window capture without a game.** With MasterCut closed, this check opens a moving red window, covers it with a green window, changes the underlying window to blue, and inspects every recorded frame. It prints PASS and the MKV path when the result matches. Keep the test windows open until it finishes.

```powershell
.\.venv\Scripts\python.exe -m scripts.check_window_capture .\window-check
```

**Test game and mic audio.** Disarm, enable the game's music, choose **Selected app only** in Settings, then save and arm again. Play a distinct sound in an unrelated app. To add a second track, enter your microphone's exact DirectShow device name. Use the following command to list device names. FFmpeg prints the devices and exits after the probe. Export the game and mic tracks separately. Listen for the game on its track and your voice on the mic track. Compare a visible action with its sound at the start and end. Windows process audio requires build 20348 or later. [Microsoft application loopback sample](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/)

```powershell
ffmpeg -hide_banner -list_devices true -f dshow -i dummy
```

Choosing **System mix (all apps)** explicitly includes other apps' playback. A display recording supports this mode, mic-only or video-only. **Selected app only** requires a selected game process. The capture worker checks the audio session PID and reports a mismatch.

## Capture controls and files

| Control | Behavior |
| --- | --- |
| Arm / Disarm replay | Capture the most recently focused eligible window. Focusing another tracked game switches sources. While an unlisted app has focus, the recorder can continue reading the last available tracked window. |
| Take Clip, tray Save replay, global shortcut | Submit the same save. Two saves can be pending. The trigger latches the last reported encoded frame. |
| Save history interval | Select a start and end within retained recorded time. A range that expired while the dialog was open is reported. |
| Record display | Choose a display explicitly. Everything visible on that display can appear in the recording. Pause, resume and stop from the app or tray. |
| Close / Minimize / Return to Tray | On a desktop with a system tray, the controller continues running. Use **Open MasterCut** to reopen or **Quit** to finish and exit. Without a tray, closing the window finishes and exits. |
| Settings | Set history from 1 to 120 minutes, shortcut clips of 15/30/60/180 seconds, 720p/1080p, 30/60 fps, bitrate, memory limit, storage locations and shortcut. A shortcut conflict preserves the previous binding. |

Automatic recording follows a native window. Tabs inside one browser window share that capture surface. For testing game isolation, use separate applications with distinct executables.

The desktop stores clips in the configured media folder, initially `Videos/MasterCut/Clips/Apps`. A clip spanning two games is one file indexed under both. Windows stores settings under `%APPDATA%\MasterCut`, the index under `%LOCALAPPDATA%\MasterCut\State` and temporary segments under `%LOCALAPPDATA%\MasterCut\Cache`. Linux uses the corresponding XDG config, state and cache locations. The app displays paths and an estimated storage requirement in Settings.

Normal disarm clears unneeded rolling segments after pending saves finish. Accepted saves have recovery records. On restart with the same storage folders, MasterCut retries saves with readable source segments and reconciles completed clips with the index. If a segment is unreadable or space is exhausted, the affected request and its diagnostic location are retained. System lock notifications disarm capture and require you to arm again on unlock.

## Linux/X11

Run on an X11 desktop with the Composite extension, Python 3.12 or 3.13, FFmpeg, ffprobe and Qt's XCB platform prerequisites. Window capture reads the selected window's backing pixmap. The current implementation supports little-endian true-color windows with 32-bit pixel storage. Display capture uses `x11grab`. Optional per-app audio requires a PulseAudio-compatible server, `pactl`, `parec` and one identifiable playback stream belonging to the selected process. PipeWire can provide the PulseAudio interface. Enter a Pulse source name for the mic. The Wayland session has library/editor access only.

```sh
bash run.sh --doctor
bash run.sh
```

## Terminal workflows

The desktop and terminal share the replay controller and per-user recording lock. Quit one before starting the other. The terminal writes saved replays under `<directory>/clips` and registers them in the same library. Enter saves a clip. H saves the available history (H then Enter on Linux). Ctrl+C finishes accepted saves.

```powershell
.\.venv\Scripts\python.exe -m src.MasterCut --match glob --target "notepad.exe"
.\.venv\Scripts\python.exe -m src.MasterCut --windows-capture wgc --match glob --target "ROB RUN.exe" --target "SecondGame.exe" --replay recordings
.\.venv\Scripts\python.exe -m src.MasterCut --windows-capture wgc --match glob --target "notepad.exe" --record recordings
.\.venv\Scripts\python.exe -m src.MasterCut --demo demo-recordings
```

`--record DIRECTORY` makes one continuous MKV from the first match. `--replay DIRECTORY` follows eligible targets and accepts `--history-minutes`, `--clip-seconds` and the Windows `--game-audio` switch. The older terminal default on Windows is GDI. Select `--windows-capture wgc` for games. The GUI selects WGC automatically. `--demo` writes a three-second replay from a generated source and can run without a graphical session.

`Play_ROB_RUN.cmd` launches the Windows game-audio terminal workflow. `Test_ROB_RUN_audio.cmd` additionally saves up to ten seconds of incoming source PCM under `recordings/diagnostics` for audio troubleshooting. For the optional libobs window comparison, install `requirements-obs.txt` and use `--obs-record clip.mkv` with `--match` and `--target`.

## Test and build

Run the portable tests from the extracted folder. Hardware checks and measured release targets are listed in the progress report.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s Tests -v
```

On a disposable X11 display, include native window occlusion, shortcut, preview, display capture, window restoration and terminal checks. This test switches focus on that display.

```sh
MASTERCUT_TEST_X11=1 .venv/bin/python -m unittest discover -s Tests -v
```

Build a portable Windows folder locally using x64 Python, a static FFmpeg build with the required features, and a working `--doctor` result. The script installs build dependencies, runs the tests, bundles Qt assets and both media tools, and checks the packaged UI and generated replay with a clean PATH. Add `--installer` when Inno Setup 6's `ISCC.exe` is on PATH. Its per-user installer offers sign-in startup unchecked by default. Native Windows installation and uninstallation still need a clean-machine run.

```powershell
python scripts\build_windows.py
python scripts\build_windows.py --installer
```
