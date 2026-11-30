# MasterCut recorder

This console build records a matched window and saves recent video while the recorder keeps running. Windows supports Ctrl+Alt+S from inside a game. Windows and X11 also accept Enter in the MasterCut terminal. Capture stays on the first matched window for the session.

Game audio capture now drains process audio independently of writes to FFmpeg and
the diagnostic WAV. Up to two seconds of pending audio can be held in memory.
A sustained overrun raises a capture error.

## Audio quality check

Use Play_ROB_RUN.cmd for ordinary recording. To compare the audio source with
a saved clip, start the game music first, then run Test_ROB_RUN_audio.cmd and
focus the game. After ten seconds, save and stop normally. The comparison
launcher stores up to ten seconds of the capture library's incoming PCM in
recordings/diagnostics/game-source-….wav, before pipe buffering and encoding.
It also produces normal replay clips. Periods without source packets are
omitted from the diagnostic WAV. The regular launcher does not request a WAV.

## Windows replay controls

Enter saves the recent clip. Press H once in the running console to export all
available history into recordings/clips/history-….mkv. Wait for the Saved line
before closing the console. The recorder tries Ctrl+Alt+S, then Ctrl+Alt+F9,
then Ctrl+Alt+F10 if another program owns the preceding shortcut. Read the
ready message for the active key. Successful shutdown clears unsaved history.

## Play ROB RUN with game audio

Extract the ZIP, open the MasterCut folder and run **Play_ROB_RUN.cmd**.
The launcher uses the previous build environment when available and installs
the Windows audio wheel. Open the game and enable its music. Leave an unrelated
song playing in a browser, perform an action with a visible and audible cue,
then press Ctrl+Alt+S and open the newly printed clip. Listen for the game's
music, check that browser audio is absent, and compare the action with its sound.
Repeat after toggling the game music off and on and saving twice.

The opt-in `--game-audio` switch adds 48 kHz stereo game sound to Windows replays.
The capture worker opens an application audio stream and checks its PID against
the detected game. If the audio session fails it reports a failure in capture.log.
Turn on in-game sound before starting capture. Process loopback requires a
supported Windows build (20348+); the launcher expects x64 Python.
Buffer PCM adds about 0.69 GB/hour. Saved clips use AAC at 192 kb/s.
Continuous manual recording and sessions launched without the switch use video only.

## Windows game with frozen video

Use Windows Graphics Capture for a game whose GDI recording repeats one image.
This mode binds the gfxcapture source to the native window handle from the focus detector.
With the game open, run the following in the project folder after building:

```powershell
.\.venv-build\Scripts\python.exe -m src.MasterCut --windows-capture wgc --match glob --target "ROB RUN.exe" --replay recordings
```

The packaged executable accepts the same arguments. Move in the game for ten seconds,
save with Ctrl+Alt+S, and play the newly printed MKV. If startup fails, inspect
the session's capture.log. The FFmpeg build must provide gfxcapture with the hwnd
option. Check with `ffmpeg -hide_banner -h filter=gfxcapture`. For exclusive
fullscreen games also test windowed or borderless mode.

## Build on Windows

1. Install 64-bit Python 3.12 or 3.13 with the python command on PATH. For the first build, allow internet access for the Python dependencies. [Python for Windows](https://www.python.org/downloads/windows/)
2. Download a current **static** Windows FFmpeg release. The Gyan release essentials ZIP is one option. Extract it and put the directory containing both `ffmpeg.exe` and `ffprobe.exe` on PATH. For a single PowerShell session, use `$env:Path = "C:\Tools\ffmpeg\bin;$env:Path"`, changing the folder to your actual location. [Windows FFmpeg downloads](https://ffmpeg.org/download.html#build-windows)
3. Extract this project to a writable directory and open PowerShell in the folder containing this README. Run:

   ```powershell
   python --version
   ffmpeg -version
   ffprobe -version
   python .\scripts\build_windows.py
   ```

4. The script creates a local build environment, runs the recording and Win32 adapter tests, builds the console executable, copies the media tools, runs the packaged demo and decodes its output. On success it prints the precise launch command. Each build has its own directory under `dist`. Keep the entire generated `MasterCut` folder together.
5. Run the printed command. Open Notepad, focus it, and type something that changes on screen. After five seconds press **Ctrl+Alt+S** while still in Notepad. Wait for **Saved** and open the MKV from the printed path. Once the buffer has warmed up, repeat after 35 seconds and press the shortcut twice, two seconds apart. Try the same sequence with your game executable. **Ctrl+C** in the terminal finalizes pending saves and exits.

If the shortcut is in use, MasterCut prints a registration error. Press Enter in the MasterCut terminal to save. If you see focus messages but get a capture error, open the printed `capture.log`; check that the FFmpeg build supports `gdigrab` with `hwnd=` and the `libx264` encoder. A black recording from a game is a capture-backend result even when the focus handle is correct.

## Run directly from source

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-monitor.txt
.\.venv\Scripts\python.exe -m src.MasterCut --demo recordings
.\.venv\Scripts\python.exe -m src.MasterCut --match glob --target "notepad.exe" --replay recordings
```

Linux X11, with Python 3.10+, FFmpeg, ffprobe, x11grab and libx264 available:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-monitor.txt
.venv/bin/python -m src.MasterCut --demo recordings
.venv/bin/python -m src.MasterCut --target Blender --replay recordings
```

The demo uses generated moving video and automatically saves a three-second replay. Live recording begins on the first match. Pass the folder where you want clips and buffer files. A relative folder such as `recordings` is resolved from the terminal's current directory.

| Option | Behavior |
| --- | --- |
| `--replay recordings` | Write two-second MKV segments and save replays to `recordings/clips`. |
| `--clip-seconds 15` | Choose 15, 30 (default), 60 or 180 seconds. A cold save contains all frames available so far. |
| `--history-minutes 60` | Keep 1–120 minutes of rolling video for this session. Default 60. The history must cover the selected replay length. |
| `--record recordings` | Make one continuous MKV until Ctrl+C. |
| `--match glob --target "game.exe"` | Select a target by title, class or executable glob. Running with no arguments lists current focus changes. |

### Timing, disk use and shutdown

The encoder writes 30 fps H.264 at the source size, padded to even dimensions. Each save snapshots the latest frame count reported by FFmpeg when MasterCut handles the command. The active tail can take up to the next two-second segment boundary during normal capture. Accepted saves keep their input segments until assembly and verification finish. Saves are serialized, with up to eight outstanding. Each MKV is published under a unique name once its packet count and duration are verified. The console reports its actual length.

Only saved clips persist after a successful normal exit. A session that fails can leave `session-…` containing logs and buffer files for diagnosis. After MasterCut has stopped, that session directory can be removed manually. The capture worker requests a clean FFmpeg stop if its connection to the controller disappears. A controller crash can still interrupt pending replay saves.

At 8 Mb/s nominal video, budget approximately 3.6 GB per hour plus saved clips, format overhead and in-progress work. MasterCut checks for a 512 MiB free-space reserve before starting and during capture. The current CLI saves the latest interval. History browsing, saved settings, target switching, microphone tracks, tray controls, an editor and an installer remain follow-on work.

### Verification

Run these from the project root using the same Python environment:

```sh
python -m unittest Tests.test_recorder Tests.test_replay -v
python -m unittest Tests.test_replay_retention -v
```

The first suite decodes numbered frames to check cold, overlapping and shutdown saves, holds a save open through eviction, and exercises failures. The second feeds small frames to FFmpeg faster than real time and checks rollover at one and two hours of media time. Windows packaging, global shortcut delivery, game-window pixels, input-to-frame latency and 1080p performance need on-device verification.

### Focus matching

The existing Windows detector samples focus every 250 ms. A rule can use an exact window class (`--match class`), a title substring (`--match substring`, the default), or a glob over title, class or executable name (`--match glob`). Comparisons ignore case. Title and class matching still work when Windows denies access to a process and supplies those window fields.

Run `python -m unittest Tests.test_windows_detection` for the mocked Windows adapter checks or `python -m Tests.test_detection` for the interactive focus-switching check.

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
