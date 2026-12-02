# Test build checklist

Source: `TestPlan.md`. Tick items as they land. Update the metrics line after each phase.

Metrics (functions executed / 596): baseline 209 (35 %). Current after Phase 4: 561 / 596 (94 %), solid modules 52/55 (95 %), lines 91 %. Owner chose to build past the 60 % plan target. 769 tests, about 28 s

## Phase 0: foundations (target ~223, 37 %)
- [x] `pyproject.toml` (pytest + coverage config)
- [x] `requirements-dev.txt`
- [x] `Tests/conftest.py` (env isolation, config snapshot, Qt teardown, markers, media fixtures)
- [x] `Tests/support/fakes.py`, `Tests/support/media.py`
- [x] `Tests/tools/function_coverage.py`
- [x] Reorganize existing tests into `unit/ qt/ integration/ x11/ windows/ slow/ manual/`
- [x] Fix stale `test_logo_tracks_recording_signal`
- [x] Remove subprocess hack from `test_pyav_editor` widget test (run in-process)
- [x] Mark `test_av_sync` as `slow` + `timing`
- [x] Move `test_detection.py` to `Tests/manual/`
- [x] Suite is green headless (no abort, no failure)
- [x] `.github/workflows/tests.yml`
- [x] `.gitignore` additions (coverage.json, junit.xml)

## Phase 1: core data + function tests (target ~283, 47 %)
- [x] Config: Window, AudioDevice/Input/Output, RecordingSettings, Config, ReadWrite
- [x] Media: ClipInfo, Probe, Audio, Export, Thumbnail
- [x] Storage: ClipRepository
- [x] Recorder: Buffer, Clipper, Encoder, AudioFeeder, FrameComposer, CaptureThread
- [x] Hotkey (fake pynput)
- [x] Detection base, AudioDetection base
- [x] PulseAudio backend (fake pactl)
- [x] Pipeline integration (Encoder -> Buffer -> Clipper -> export)

## Phase 2: Qt widgets + service (target ~341, 57 %)
- [x] RecordingService
- [x] Settings: WindowSetting, WindowSettingsList, AudioSetting, AudioSettingsList
- [x] Settings: Recording, Storage, Settings, AppConfigure
- [x] SystemTray, RunningConflict, PickWindow
- [x] MainWindow, Theme
- [x] Library

## Phase 3: editor (target ~357, 60 %)
- [x] VideoTrack, AudioTrack, AudioTracks
- [x] AudioMixer, VideoPlayer
- [x] Editor

## Phase 4: stretch
- [x] Windows backend extras through mocks (`Tests/windows/test_windows_extras.py`)
- [x] Windows CI job prepared: POSIX-only tests carry the `posix` marker and skip on Windows; the job itself is unverified (no Windows machine here), so it stays `continue-on-error`
- [x] SingleInstance (in-process socket tests plus a second process for open, quit, crash and hung-instance cases)
- [x] MasterCut.py factories, `--doctor`, option parsing and the start-up wiring of `main()`; `Monitor.py`
- [x] X11 detection and capture against a private Xvfb with synthetic EWMH properties (`Tests/xvfb`)
- [x] `.ui` vs `Templates/*.py` drift check, and `PatchTemplates` tests

## Findings while building
- [ ] BUG: `ReadWrite.save()` raises `NotADirectoryError` instead of returning False when the parent path is a file (xfail test in `unit/test_readwrite.py`)
- [ ] OPEN: `Tests/slow/test_av_sync.py` fails on this machine (audio shifts about 300 ms after a 3 s encoder stall, limit 100 ms). Pre-existing; the nightly `slow` job stays red until triaged
- [ ] BUG: `SingleInstance._otherPid` unpacks four values from `QLockFile.getLockInfo()`; PySide6 6.12 returns three, so killing a hung instance raises `ValueError` (strict xfail in `Tests/qt/test_single_instance.py`)
- [ ] Note: pydantic `validate_assignment` + the regex validator leaves a bad pattern stored after raising (characterised in `unit/test_window_rule.py`)

## Wrap-up
- [x] README "Develop" section updated
- [x] `structure.md` lists new test folders
- [x] `MasterCut-Plan.md` test section references `TestPlan.md`
- [x] Gates ratcheted to reached values
