# Windows convenience package 0.2

Start with **START-HERE.txt** and double-click **Start-MasterCut.cmd**. The launcher automates dependencies and a separate portable OBS desktop configuration. The manual backend instructions below remain useful for development; the installed package uses `%LOCALAPPDATA%\MasterCut\mastercut.json`.

# MasterCut backend 0.1

A Python backend prototype for the Windows portion of the MasterCut school project.
The UI can call the same services used by the command-line interface. OBS supplies
capture and encoding; MasterCut supplies control, configuration checks, application
watching, a clip catalog, hotkey handling, and FFmpeg exports.

## What this version is (and is not)

This is an OBS-controlled prototype, not an embedded standalone recording engine.
OBS must be running locally with a dedicated profile and scene collection. Scenes,
encoders and audio routing are configured manually in OBS for this first version.

It uses OBS's encoded replay buffer, not the earlier proposed rolling MKV segment
buffer. Saving a replay writes an MKV file. It does not continuously persist the
replay history to disk and does not implement 1–2 hour history retention. Those
are future requirements; a replacement CaptureEngine can implement that design.

No GUI, tray menu, thumbnail generation, embedded preview player, or Linux-specific
capture setup is included. Configuration for recording quality/FPS currently lives
in OBS. The 4 GB total RAM ceiling and stutter-free gaming are NOT verified or
enforced. Include OBS and FFmpeg processes when measuring resource usage.

## Windows setup

Use Python 3.11+ and a current OBS Studio version with WebSocket v5. Install FFmpeg
and ensure `ffmpeg.exe` and `ffprobe.exe` are on PATH (or set their full paths in
mastercut.json). FFmpeg must include libx264 and AAC encoding for accurate trims.

In PowerShell, from this extracted folder:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[hotkeys]"
.\.venv\Scripts\python.exe -m mastercut init --root "$env:USERPROFILE\Videos\MasterCut"
```

This creates mastercut.json in the current folder and recordings, exports and a
SQLite catalog beneath the configured data root. The configuration file itself
is an explicitly selected write path. No administrator rights are normally needed.

### Configure OBS once

1. Create and select a profile named **MasterCut** and a scene collection named
   **MasterCut**. Do not use your personal streaming setup for this prototype.
2. Under Output, select **Simple** mode. Set recording path to your configured
   root plus `\recordings`. Select **MKV** recording format. Disable automatic
   remuxing under Advanced settings. Do not enable file overwrite.
3. Enable Replay Buffer and set its duration to **180 seconds**, matching
   `clip_seconds` in mastercut.json. If available, choose a modest replay-memory
   allowance (e.g. 512 MB); this is not a limit on the total application memory.
   Pick a recording quality distinct from “Same as stream” and a hardware encoder
   where supported. Configure resolution and FPS in OBS's Video settings.
4. Create **MasterCut Desktop** with a Display Capture source for the desired
   monitor. Configure its audio deliberately.
5. For game capture, create one separate scene per game. Configure its Game Capture
   source to target that game's window. Configure application-only audio capture
   in OBS if supported by your Windows/OBS combination; disable global Desktop
   Audio when it would otherwise record unrelated applications. A process-name
   match does not itself isolate video or audio. Test the scene while the game runs.
6. Under Tools -> WebSocket Server Settings, enable the server on port 4455,
   enable authentication, and copy the password. In the PowerShell session:

```powershell
$env:MASTERCUT_OBS_PASSWORD = "your OBS WebSocket password"
.\.venv\Scripts\python.exe -m mastercut doctor
```

The password is read from the environment and not saved in the settings file.
Connections are restricted to localhost by this client. Use OBS's own settings
and firewall if the server should be inaccessible from other computers.

`doctor` checks profile/collection identity, output directory, MKV configuration,
replay duration, scenes, and available disk space. It does not verify the actual
pixels/audio being captured. Restart OBS after changing output settings if needed.
The exact profile parameter compatibility needs validation against your OBS build.

## First live clipping test

Keep OBS open. Run these commands, waiting at least 10 seconds between starting
and saving:

```powershell
.\.venv\Scripts\python.exe -m mastercut buffer-start
.\.venv\Scripts\python.exe -m mastercut status
.\.venv\Scripts\python.exe -m mastercut clip
.\.venv\Scripts\python.exe -m mastercut list
.\.venv\Scripts\python.exe -m mastercut buffer-stop
```

Open the returned MKV and confirm motion and audio. A newly started buffer only
contains footage recorded since it started. The requested duration is an upper
bound; encoder/keyframe behavior and memory limits can affect actual duration.
OBS continues running and buffering when a one-shot CLI command exits.

For continuous on-demand desktop recording:

```powershell
.\.venv\Scripts\python.exe -m mastercut record-start
.\.venv\Scripts\python.exe -m mastercut record-stop
```

The prototype rejects starting another output or changing scenes while an output
is already active. Finish/stop it before selecting a different source.

## Game detection and global hotkey

List process names with `python -m mastercut apps`. Edit the `applications` object
in mastercut.json, mapping exact executable basenames to existing OBS scene names:

```json
"applications": {
  "your-game.exe": "MasterCut Your Game"
}
```

Run `python -m mastercut watch` to poll once per second. It starts the replay buffer
for the first matching configured application and stops its buffer when that
application exits. It does not detect highlights/events. Multiple matches use
configuration order; an active session is never switched mid-recording.
Unsaved history is discarded when the buffer stops, so save wanted clips first.

In a second terminal with the same configuration and OBS password environment,
run `python -m mastercut hotkeys`. Ctrl+Alt+S saves a clip. The listener queues work
off the keyboard callback and ignores repeated presses while a save is pending.
Ctrl+C exits the listener. A cross-process file lock prevents overlapping
MasterCut capture commands; a busy operation reports an error instead of waiting.
Do not control recording simultaneously from OBS or other WebSocket clients.

Automatic clips saved by a separate CLI/hotkey process currently have an empty
application tag; a shared in-process UI service preserves the application tag.
This metadata handoff is a known follow-up, not a capture failure.

## Export and trim

These commands do not require OBS:

```powershell
python -m mastercut export "C:\Users\YOU\Videos\MasterCut\recordings\Replay.mkv"
python -m mastercut export "C:\Users\YOU\Videos\MasterCut\recordings\Replay.mkv" --start 5 --end 20
python -m mastercut export "C:\Users\YOU\Videos\MasterCut\recordings\Replay.mkv" --start 5 --end 20 --audio 0
```

Whole-file export remuxes existing streams to MP4 without re-encoding. It fails
with a useful FFmpeg error if the source codecs cannot be stored in MP4. Trimming
re-encodes to H.264/AAC for accurate boundaries; it is slower and lossy. `--audio`
without indices creates a silent export; omit the flag to keep all audio tracks.
Indices are zero-based among audio streams. Source files are never overwritten.
Exports receive unique names; failed exports remove their partial file. Outputs
are added to the SQLite library. Imported files outside the root are read-only.

## Connecting PySide6

Construct Settings, Storage, ObsCapture, RecordingService and MediaService once
for the application. RecordingService exposes `status`, `start_buffer(scene,
application)`, `save_clip`, `stop_buffer`, `start_recording(scene)` and
`stop_recording`. Storage.list(application=None) supplies the clip library;
MediaService.probe(path) supplies durations and audio streams. Methods return
plain dictionaries/paths or raise exceptions for the UI to display.

Run blocking calls in a dedicated Qt worker thread; never save/export on the GUI
thread. Return success/error signals to the UI. Serialize capture requests through
one RecordingService. Keep long exports on a separate worker. The backend does
not import Qt, so Evan's Linux integration can share these services.

Encapsulation: service methods control transitions and path validation; callers
do not manipulate OBS output state directly. Abstraction: CaptureEngine describes
operations independently of OBS. Polymorphism: a future native Windows/Linux
engine can satisfy the same interface. Tests use a simulated OBS client; that is
not evidence of real Windows capture correctness.

## Verification

```powershell
python -m unittest discover -s tests -v
```

Tests cover configuration, capture transitions, protected paths (including symlink
escapes where available), disk reserve failures, stopping despite low disk space,
metadata deduplication, watcher behavior, and stale replay-save timeouts. The
FFmpeg integration test generates synthetic audio/video, remuxes it, trims it,
checks duration and removed audio, and rejects invalid ranges/track selections.

Tests were run in a Linux development environment. Windows recording, global
hotkeys, game audio isolation, Windows file locking, encoder support and game
performance need testing on your machine. See REQUIREMENTS.md for status.

## Failure behavior and limits

- Disk reserve is checked before starts, saves and exports; the watcher checks
  repeatedly. Manual long recordings do not yet have continuous disk monitoring.
- Exports may still exhaust space after a successful preflight check. A failed
  export cleans its partial output; OBS handles its own recording-write failures.
- If a replay save times out, check the recordings folder/OBS before retrying.
  The file may have finished later; unindexed files are not automatically imported.
- Do not edit OBS's profile or collection during capture. Identity guards reject
  actions against another profile; finish an affected output manually in OBS.
- Normal output paths are constrained to the configured root. This is not an OS
  sandbox: OBS maintains its own settings/logs outside that root unless separately
  configured (e.g. a dedicated portable OBS installation). Thus the full project's
  strict no-writes-outside-configured-paths requirement is not yet satisfied.
- Process matching uses names, not executable hashes or foreground-window tracking.
- No recording deletion, cloud upload, event detection or OCR is implemented.

## References

- OBS WebSocket v5 protocol: https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md
- Python client: https://github.com/aatikturk/obsws-python
- FFmpeg options and stream selection: https://ffmpeg.org/ffmpeg.html
