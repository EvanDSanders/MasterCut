# MasterCut 0.3: direct libobs architecture and revised plan

## Architecture change

The external OBS Studio adapter has been replaced in this package. There is no
`obsws-python` dependency, OBS profile generation, scene-collection generation,
WebSocket port/password, or `obs64.exe` launch. The older builds remain separate.

The PySide6 UI controls a Python worker through inherited stdin/stdout pipes. The
worker uses explicitly typed ctypes bindings to the OBS 32.0.2 x64 C API. It loads
`obs.dll`, Direct3D 11 graphics, selected capture/audio plugins and encoders. It
creates its own scene, sources, audio mixers and replay/recording outputs. The
worker is part of MasterCut, not the OBS Studio application. A separate process
isolates native failures from the UI and permits terminating a hung capture engine.

Native logs go to stderr/capture.log; a separate stdout handle carries JSON replies.
Requests have sequence IDs; a timeout terminates the worker rather than allowing a
late reply to satisfy another command. Saved replay completion uses the libobs
`saved` signal before reading its path. Output stop waits for libobs's stop signal.

Application selection, buffering decisions, hotkeys, catalog and export remain
MasterCut responsibilities. libobs does not supply a whitelist or finished Qt UI.
OBS's FFmpeg output module may spawn `obs-ffmpeg-mux.exe`; this is a muxing helper,
not OBS Studio. FFmpeg exports run independently so monitoring/hotkeys remain live.

## How the previous proposed changes change

| Previous proposal | Revised implementation / status |
|---|---|
| Manage a dedicated OBS Studio process | Removed; MasterCut owns a native-library worker |
| Hide/minimize OBS and configure profiles/scenes | Removed; direct source/encoder/output construction |
| Manage WebSocket connectivity/password | Removed; private inherited pipes, no listening socket |
| Select running apps or browse executable | Added in the PySide6 Applications tab |
| Add/remove/enable/disable/reorder whitelist | Added and persisted; executable paths are matched |
| Automatically buffer selected apps | Added; starts on launch if an app/window is already present, or when it appears later |
| Recover from launcher/window changes | Window matching and process polling added; launcher-child relationships and per-window overrides still pending |
| Continue across Alt+Tab | Current policy: remain on the same selected app; actual game behavior needs Windows testing |
| Several selected apps running | Current policy: first eligible saved-list entry while idle; one active buffer |
| Configurable global hotkey | Native Windows RegisterHotKey thread plus Qt key-sequence editor; live registration errors and held-key suppression |
| Audio configuration | Application/system choice and default mic on a separate track; device picker and live audio-isolation verification pending |
| Recording quality controls | Duration/memory/resolution/FPS/bitrate/encoder settings added; native changes require idle-worker restart |
| Desktop/display selection | Desktop mode added for the first display; multi-monitor selection UI remains pending |
| Tray | Open, Save Clip, pause monitoring, Exit; close-to-tray configurable |
| Pause/resume manual recording | Calls libobs pause support; output/Windows acceptance test pending |
| Clip library | Application/date text filtering; application labels preserved; basic Qt preview and file import for preview/export |
| Trimming/export/audio tracks | Existing FFmpeg service integrated with trim range and track selectors; separate export worker |
| Disk/error monitoring | Disk reserve checked each monitoring tick and before save/export; failures exposed; capture log rotates at worker start |
| Crash recovery | Worker timeout/exit detection and explicit reconnect added; automatic catalog recovery/retry policy still pending |
| Windows startup | Not enabled or implemented; requires user decision |
| 1–2 hour history | Not implemented; RAM replay is unchanged by the library migration |
| 4 GB total memory / stutter targets | Not enforced or verified; must measure GUI, worker, helper and export processes |
| Linux portability | Controller/config/catalog/export remain separate from Windows-native dependencies; Linux capture/hotkeys not implemented here |
| Dependency setup | Pinned official runtime download with verified SHA-256; no OBS Studio install/launch |
| Standalone offline EXE | Not provided; this is a source + online launcher package |

## Provisional product decisions

The earlier questions about lifecycle, history, audio and defaults were not yet
answered. Current defaults are listed in START-HERE.txt and should not be mistaken
for decisions approved by the whole team. Selected apps trigger capture without
manual buffering. Automatic monitoring is persistent and enabled by default.

Application-only audio remains a requirement to validate, not an assurance inferred
from setting a boolean. Source property support is checked; no system-audio fallback
is made without the user selecting it. The software cannot prove audio isolation
without a real Windows recording test.

## Test evidence and boundaries

- Controller/config/storage/hotkey-parser tests: run in Linux.
- PySide6 UI control-wiring tests: run using the offscreen Qt platform. Application
  add/disable/remove/reorder and monitoring preferences persist correctly.
- UI rendering: all four tabs instantiated and rendered offscreen. This does not
  verify Windows tray behavior or playback devices.
- FFmpeg integration: generated actual synthetic audio/video, remuxed, trimmed,
  checked duration and audio removal, and rejected invalid inputs.
- Pinned Windows runtime: downloaded and SHA-256 verified; native binding names
  checked against the actual obs.dll PE export table. This is a static compatibility
  check, not execution of native capture.
- ctypes x64 structure size/offset checks: performed for the declared ABI. They do
  not replace a compiled Windows ABI/integration test.
- Windows DLL loading, Direct3D, game/window hooks, process audio, hotkey registration,
  Windows installation and real-time performance: NOT run here.

The developer machine is Linux. This is an experimental implementation candidate.
A passing non-Windows suite is not evidence that this records correctly on Windows.

## Windows acceptance sequence

1. Run the launcher on x64 Windows. Confirm there is no obs64.exe process or OBS
   Studio window. The native worker should reach Ready without a DLL/module error.
2. Buffer desktop, wait 10 seconds, save twice. Inspect both MKV files for video,
   audible system sound, synchronization and distinct names.
3. Add an ordinary app using Window capture. With automatic monitoring enabled,
   launch/relaunch it and confirm capture starts without a Start Buffer click.
4. Test the same app already running when MasterCut starts. Close/minimize/Alt+Tab
   and confirm the selected lifecycle behavior without recording unrelated windows.
5. Test a game using its actual executable and appropriate capture method. Test
   application-only audio while a browser plays different audio.
6. Rebind the global shortcut, put another app in focus, and verify saving. Test
   held keys, reserved combinations and elevated games.
7. Close to tray, save again, then Exit. Confirm worker outputs stop and no native
   worker remains. Existing saved files must remain playable.
8. Preview and export a real clip; test microphone track selection and pause/resume.
9. Test low disk, abrupt worker exit, invalid encoder, missing window and duplicate
   executable basenames. Verify helpful errors and preserved completed clips.
10. Measure aggregate RAM/CPU/GPU and frame-time impact during long recording and
    repeated saves; adjust encoding defaults based on evidence.

## Runtime and licensing references

Runtime release: https://github.com/obsproject/obs-studio/releases/tag/32.0.2
Runtime source: https://github.com/obsproject/obs-studio/tree/32.0.2
Frontends API: https://docs.obsproject.com/frontends
Core API: https://docs.obsproject.com/reference-core
Replay output source: https://github.com/obsproject/obs-studio/blob/32.0.2/plugins/obs-ffmpeg/obs-ffmpeg-mux.c

The source package is marked GPL-2.0-or-later and includes the GPL text. Third-party
components retain their respective notices/licenses in the downloaded distribution.
A future redistributed binary installer needs an appropriate source/notice delivery
process; merely replacing OBS's UI does not remove its licensing obligations.

## v0.3.1 startup repair

The uploaded Windows log shows obs-ffmpeg and win-capture failing with loader error 126, COM mode mismatch 0x80010106, and encoder helper CreateProcess error 2. The worker now enables DEFAULT_DIRS before adding the runtime directories, delegates COM ownership to libobs, and runs a private copy of the real base Python interpreter beside OBS helper executables. PYTHONHOME points to the installed base Python and PYTHONPATH retains the installed package paths. These changes are confined to the capture subprocess. Required plugin open/init failures are reported explicitly. The package version stamp advances to force installation of this update.

Validation: 30 non-Windows tests; no live Windows recording verification.
