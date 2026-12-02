MasterCut Structure

- src
  - __init__.py
  - MasterCut.py    (main)
    > Builds the platform objects, wires them to the window, tray and hotkey, and runs the Qt loop.
  - SingleInstance.py
    > Lets only one MasterCut run per user; the second launch can open or replace the first.

  - - - Configuration/ - - -

  - Configuration/
    > Type definitions and settings management
    - DataTypes/
      > Data storage objects that will contain information
      - Window.py
        > A window-matching rule: match type (class, substring, glob, regex), pattern, name, enabled
      - AudioDevice.py   (abstract)
        > Audio-device matching rule. Same match types as Window, tested against the device description and node name
        - AudioOutput.py
          > Rule for an output (type tag `Out`): game or desktop audio, recorded from the output's monitor
        - AudioInput.py
          > Rule for an input (type tag `In`): e.g. a microphone
      - RecordingSettings.py
        > Validated settings: RAM limit, resolution, fps, bitrate, clip duration and delay, history length, chunk length, audio recheck time, video folder, hotkey, monitoring enabled. Also the Buffer/Apps/Exports paths
    - Config/
      > Control and manage settings
      - Config.py
        > Global `CONFIG` (windows, audio rules in track order, settings) and helpers to read and edit it
      - ReadWrite.py
        > Atomic versioned JSON on disk with Pydantic. A bad file is kept as `.bad` and the last valid config stays

  - - - BackgroundDetection/ - - -

  - BackgroundDetection/
    > Detection of windows, focus and audio devices (abstract, platform independent)
    - Detection.py   (abstract)
      > Finds every open window matching a rule. The most recently focused match is the recorded window; an unrelated focus never changes it. Signals: matchesChanged, targetChanged
    - AudioDetection.py   (abstract)
      > Scans audio devices and application streams on a timer, matches the rules, finds the stream of the recorded window and the default output. Signals: devicesChanged, refreshed

  - - - Recorder/ - - -

  - Recorder/
    > Handles capturing frames and audio, the rolling buffer and building clips
    - WindowProvider.py   (abstract)
      > FrameSource (one window or display) and WindowProvider (creates sources, lists windows and displays)
    - Capture.py
      > Capture thread: grabs frames, fits them to a fixed canvas, feeds the encoder and the audio feeders. The source can change while running
    - Encoder.py
      > ffmpeg command and process: raw video and one PCM pipe per audio track in, H.264/AAC MKV chunks out
    - AudioFeeder.py
      > One thread per audio track writing real-time PCM to its pipe: the device or stream, else silence. Keeps tracks from shifting and reports device joins and leaves
    - Buffer.py
      > The chunk folder: lists, selects the last chunks of one session, pins them while a clip is built, prunes old ones
    - Clipper.py
      > Joins chunks into a clip without re-encoding and stores the clip information. Names the clip folder and file
    - RecordingService.py
      > Owns the recording state. Follows the recorded window, enables or disables auto recording, runs manual desktop or picked-window recording, takes clips, logs games and device connections, watches disk and memory

  - - - Media/ - - -

  - Media/
    > Qt-free media code
    - ClipInfo.py
      > Pydantic ClipInfo stored as JSON in the clip's MKV tag `MASTERCUT`: id, name, times, game, game spans, other detected games, audio tracks with connected spans, size, fps, bitrate. Read, write and trim it
    - Probe.py
      > Duration, size and audio stream names of a file
    - Audio.py
      > Decodes audio streams and builds volume envelopes
    - Export.py
      > Trims and exports a clip with the selected audio tracks and clip information

  - - - System/ - - -

  - System/
    > Operating system features
    - Hotkey.py
      > Global Take Clip shortcut using pynput

  - - - Platforms/ - - -

  - Platforms/
    > Platform specific modules that implement the abstract classes. Windows is not written yet
    - LinuxX11/
      - Detection.py
        > Window detection with python-xlib: focus and the window list
      - WindowProvider.py
        > XComposite capture of one window (other windows covering it are not recorded), and the display under the mouse or a fixed display
      - Shm.py
        > MIT-SHM shared-memory image reads through libX11/libXext, with resize and cleanup handling. WindowProvider retains socket reads as automatic fallback. MASTERCUT_NO_SHM=1 forces socket capture
      - AudioDetection.py
        > PulseAudio / PipeWire devices and streams with pactl; sound read with parec

  - - - UI/ - - -

  - UI/
    > User Interface
    - MainWindow.py
      > Panels, Quick Actions, MasterCut Enabled checkbox, status
    - SystemTray.py
      > Tray icon: status line, recording dot, notifications and the Quick Actions
    - PickWindow.py
      > Dialog to pick a window or display to record
    - RunningConflict.py
      > Dialog shown when MasterCut is already running
    - Compile.sh, PatchTemplates.py
      > Compile Designer/*.ui into Templates/*.py and patch the imports and names
    - Designer/
      > Qt Designer .ui files
    - Templates/
      > Generated by Compile.sh. Do not edit
    - Common/
      > CSS Themes and reusable objects
      - Theme.py
        > Loads the icon and joins the *.css.py files into one style sheet
      - QWidget.css.py, QPushButton.css.py, QComboBox.css.py, QLabel.css.py, QLineEdit.css.py, QCheckBox.css.py, QScrollBar.css.py, QDialog.css.py, QMainWindow.css.py
        > Qt CSS strings per widget type
      - WindowSetting.css.py
        > Window row: red while recorded, yellow while matched
      - AudioSetting.css.py
        > Audio row: orange while its device is present
    - Editor/
      > Video editor Widgets
      - Editor.py
        > Import, Export, Save (replaces the clip), Save New (to Clips/Exports)
      - VideoTrack.py
        > Slider bar with playhead, start and end tabs. Also the shared red hatch drawing
      - VideoPlayer.py
        > Widget that plays a video
      - AudioTracks.py
        > Stack of audio tracks. Hides tracks that never had a device
      - AudioTrack.py
        > One audio track: waveform, volume, mute. Sections with no device are drawn at 60% value with red hatching
      - AudioMixer.py
        > Plays the mix of the tracks with the video
    - Settings/
      - Settings.py
        > Main settings panel
      - Recording.py
        > Recording settings and the hotkey
      - Storage.py
        > Video folder, buffer history, chunk length
      - AppConfigure.py
        > Windows tab and Audio tab: add rules, recent windows, present devices
      - WindowSetting.py, WindowSettingsList.py
        > Window rule row and scrollable list
      - AudioSetting.py, AudioSettingsList.py
        > Audio rule row (In or Out) and scrollable list
    - Library/
      > Library of videos for selection of clips. TODO
      - Library.py
    - Resources/
      - Icons/
        > Icons

- Tests/
  > pytest suite. `pytest` from the repository root; see `TestPlan.md`
  - conftest.py
    > Sandboxed HOME/XDG paths, per-test CONFIG isolation, Qt teardown, layer markers, shared fixtures (`sample_video`, `chunk_dir`, `fake_pactl`, `hold`)
  - support/
    > `fakes.py` (fake sources, providers, detection, capture, encoder), `media.py` (synthetic video), `qt.py` (mouse and wheel event helpers)
  - unit/
    > Data and function tests: rules, settings, config IO, clip info, buffer, clipper, encoder, audio feeder, capture thread, detection, hotkey, repository, thumbnails, PulseAudio backend
  - qt/
    > Headless Qt tests: settings forms, rule rows, Configure Apps panel, tray, dialogs, theme, library, main window, recording service, editor widgets and panel
  - integration/
    > Real ffmpeg and PyAV: recording pipeline, export options
  - x11/
    > Native MIT-SHM and window capture tests; skipped without an X server
  - xvfb/
    > X11 detection and capture against a private Xvfb with synthetic window-manager properties; skipped without the Xvfb binary
  - windows/
    > Windows backend through fake `windows_capture` / `winaudio` modules; runs on every OS
  - slow/
    > Real-time audio/video sync test (`-m slow`)
  - manual/
    > `detection_check.py`, a script to watch live window detection. Not collected
  - tools/
    > `function_coverage.py`, the function and module coverage report and gate

- - - Video File Structure - - -

# Video File Structure

All under the configured video folder.

- Buffer/
  > Rolling buffer of 1-5sec chunks, newest still being written. Named buf_<session start ms>_<index:6>.mkv. Chunks older than the history length are deleted
  - buf_1795898469143_000000.mkv
  - buf_1795898469143_000001.mkv
  - buf_1795898469143_000002.mkv
- Clips/
  - Exports/
    > Clips saved with Save New, format Clip_<name>_<ID:3>.<format>
    - Clip_MyGameClip1_KRY.mp4
    - Clip_EpicClip26_KRY.mkv
  - Apps/
    > Clips captured. Organized by the matched window setting's name, stored as Clip<ID:6>.mkv. Desktop and picked-display recordings go in Desktop/
    - GameA/
      - ClipAKUV7D.mkv
      - ClipLI5HR4.mkv
    - GameB/
      - ClipPJ6HV3.mkv

Every clip has one video track and one audio track per slot: Game Audio first (the recorded window's own sound, or the desktop mix for a display), then one per enabled audio rule in the order of the Audio tab. A missing device is silence, so track numbers never move.
