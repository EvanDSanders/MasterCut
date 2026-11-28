# MasterCut progress

**Desktop preview — 6 of 8 demonstration milestones have passing evidence (75%).** Each row counts once. Hardware and release qualification have their own rows because several core functions can pass on one test desktop before a game on another machine is usable. The percentage measures these acceptance groups.

| # | Milestone | Evidence or remaining check |
| --- | --- | --- |
| 1 | Tracked apps and window focus | Passed. Cosmo's Windows logs show Notepad and a YouTube title entering and leaving the target. Windows detector tests pass. The X11 test enumerates native windows and sees focus changes. Older rule files and new recording preferences round-trip. |
| 2 | Isolated capture and game switching | Passed on a virtual X11 desktop. A red game window remains red under a green, unlisted window. A second tracked window contributes blue frames to the same replay. Every decoded frame was checked. A separate native test changes a covered source from red to blue. |
| 3 | Rolling replay, controls and retention | Passed. Two full-length 30-second replays ended on their respective numbered frames, with overlap. Tests cover a cold buffer, pinned segments, accelerated one- and two-hour retention, a real X11 global keypress and a Qt tray save action. |
| 4 | Manual display recording | Passed on one virtual X11 display. The output includes the selected display marker and excludes the paused interval. Terminal capture also resumed after an unmapped tracked window returned at a new size. |
| 5 | Library and playback | Passed. The same cross-game clip was visible under both app filters. Qt played the captured MKV and advanced its playback position. Recovery reindexed a file published before an interrupted database update. |
| 6 | Trim and export | Passed. A two-track fixture exported a five-second MP4 within one frame. The selected track contained its 880 Hz tone and the original checksum stayed the same. The native UI also exported a half-second trim from a captured replay. |
| 7 | Games and live audio on both target systems | Open. Qualify Windows WGC on the actual GPU and game, then test a real X11 game. Check process audio against unrelated audio, mic separation, a flash/sound cue, minimize/restore, fullscreen modes and a physical second display. |
| 8 | Clean installations and performance | Open. Build and install on a fresh Windows profile, exercise the tray and sign-in option, and perform the X11 clean-install run. Measure CPU, memory, missed frames, save latency and A/V offset while playing. Exercise real low-disk and device-loss conditions. |

## Evidence included in the source

All 34 automated tests passed on Linux with Python 3.12.14, PySide6 6.12.0, FFmpeg 7.1.5 and an X.Org dummy display with XComposite. Windows focus evidence comes from the user's live Windows session. Windows binding tests on Linux use mocked APIs. The X11 tests use real native windows, a global key event, FFmpeg and Qt playback. They invoke the tray action directly. A physical tray host, microphone and gaming GPU still require native checks.

| Test | What it exercises |
| --- | --- |
| `Tests/test_desktop_pipeline.py` | Fully decoded frame markers across two desktop replay saves, app spans, separate audio tracks and selected-track export, settings compatibility, a redirected cache, a controller process exit between accepting and assembling a save, and recovery after publication. |
| `Tests/test_x11_desktop.py` | Actual window isolation and app switching, global shortcut, tray save action, manual screen capture/pause, Qt playback/export, console replay, conflicting second instance and unmap/restore. |
| `Tests/test_recorder.py`, `test_replay.py`, `test_replay_retention.py` | Valid and invalid capture sources, separately decodable overlapping clips, controller-pipe loss, failed assembly, low-space checks and accelerated history rollover. |
| `Tests/test_audio_pipe.py`, `test_audio_jitter.py`, `test_game_audio.py` | Bounded producer/consumer buffering, delayed reads/writes and an encoded synthetic flash/tone with silence. |
| `Tests/test_windows_detection.py`, `test_obs_recording.py` | Detection bindings including denied process access, and the optional libobs recording lifecycle with mocked native components and an encoded fixture. |
| `scripts/check_window_capture.py` | An on-demand native test of the exact window capture path. It detects frozen output and green pixels from an overlapping test window. The Linux run passed. Run it again on Windows. |

## Acceptance sequence for the release

1. **Windows video.** Run the README prerequisite check and covered-window test. Then make two clips of a moving game using WGC at 1080p30. Reveal an unrelated window, resize, minimize, restore and try the game's usual fullscreen mode. Inspect motion and the end markers in both clips. Record the executable, OS build, GPU, FFmpeg version and any capture log.
2. **Live audio.** Use separate sounds in the game and an unrelated app and a distinct mic cue. Export each selected track. A game-only export should contain the game's audio alone. Run the corresponding test on X11 with a PulseAudio-compatible server. Repeat with mic-only and intentionally enabled system mix. Measure A/V offset against the plan's 100 ms limit.
3. **Operating-system integration.** On each physical desktop, hide the UI, save with the real tray menu and configured shortcut, unlock and explicitly re-arm, and record display 2. Run the Windows installer with and without sign-in startup. Verify subsequent launch after exit or process termination. The optional libobs experiment still needs a like-for-like comparison.
4. **Release load test.** At 1080p30/8 Mb/s run the plan's moving workload. Log MasterCut and its helpers together, including clip assembly. Acceptance targets are peak memory at most 4,000 MB, average CPU below 15% of machine capacity, frame loss below 1% and playable 30-second saves within 5 seconds each. Compare trigger timing against the recorded markers. Finish with capture, save, trim, export and uninstall on both clean systems.

The preview uses software H.264 encoding. FFmpeg assembles arbitrary replay intervals by re-encoding so the first and last frames can be exact. Save speed at game resolution depends on the host. Crash recovery can rebuild an accepted save while its source segments are readable. If a crash destroys a needed segment, MasterCut reports the request and retains its remaining inputs.

The Linux distribution currently launches from source. A bundled Linux installer and its uninstall cleanup remain release work. The library marks externally moved media as missing. Relocating or deleting an owned original from within the app remains open in the engineering plan.
