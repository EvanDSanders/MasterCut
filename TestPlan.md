# MasterCut Test Plan

Status: Phases 0-4 are built (see `TestChecklist.md`). The suite went past the 60 % target on purpose: 561 of 596 functions (94 %), 91 % of lines, 769 tests in about 28 s. Only the Windows CI job is unverified.
All baseline numbers were measured on 2 Dec 2026 with Python 3.12.3, PySide6 6.12, PyAV 16.1, coverage 7.18
and a headless setup (`QT_QPA_PLATFORM=offscreen`, no `DISPLAY`) to mimic CI.

## 1. Goal and success measures

Reach roughly 55-60 % of the hand-written functions and modules covered by deterministic, headless tests, weighted toward the core
paths: **recording, video, audio, editing, library, app configuration, detection, UI and settings.** Both plain data/function tests and headless
Qt (widget) tests are in scope. Everything runs on GitHub Actions without a display, GPU, sound card or game.

| Measure | How it is counted | Baseline (CI-like) | Target |
|---|---|---|---|
| Function coverage (primary) | Functions with at least one executed line, from `coverage json` (coverage >= 7.6). 596 functions in scope | 209 / 596 = **35 %** | about 357 / 596 = **60 %** |
| Module coverage | Modules with >= 70 % of their functions executed (55 in scope) | 12 / 55 = **22 %** | 34 / 55 = **62 %** |
| Modules with no executed function | Counted over all 58 hand-written modules, including the three excluded diagnostics modules | 23 | 7 (all deliberate, section 8) |
| Line + branch coverage (secondary) | `coverage report` | **49.8 %** | roughly 60-65 % (CI gate ratchets 50 → 58 %) |
| Suite health | Pass/fail/abort on a clean runner | 1 failure, 2 interpreter aborts, not collectable by pytest | green, under 5 min, no flaky retries |

"In scope" excludes generated or non-product code: `src/UI/Templates/*` (pyside6-uic output), `src/UI/Common/*.css.py`, `__init__.py`,
`src/UI/PatchTemplates.py` (build tool), `src/Monitor.py` and `src/Platforms/Windows/CheckCapture.py` (manual diagnostics).
Line coverage on its own is misleading here (it was 49.8 % while only 35 % of functions ran), so function coverage is the headline number.

## 2. What is in the repository

### 2.1 Product code (`src/`, 58 modules, about 12 k lines, 602 functions, 86 classes)

| Layer | Modules | Role | Threads / external tools |
|---|---|---|---|
| Configuration | `DataTypes/{Window,AudioDevice,AudioInput,AudioOutput,RecordingSettings}`, `Config/{Config,ReadWrite}` | Pydantic v2 models, one global in-place `CONFIG` dict, atomic versioned JSON load/save with `.bad` quarantine | none |
| Detection | `BackgroundDetection/{Detection,AudioDetection}` | Qt-signal base classes: matched windows, most-recently-focused "recorded" window, audio device/stream matching | `QTimer` polling |
| Recorder | `Buffer`, `Clipper`, `Encoder`, `AudioFeeder`, `Capture`, `RecordingService`, `WindowProvider` | Frame capture → ffmpeg segment buffer → clip assembly. `RecordingService` is the state machine (448 statements) | `CaptureThread` (QThread), `AudioFeeder` (threading.Thread + pipe), `ClipJob` (QThread), ffmpeg subprocesses |
| Media | `ClipInfo`, `Probe`, `Audio`, `Export`, `Thumbnail` | Qt-free PyAV code: metadata in the MKV tag, probing, decode + gain envelopes, trim/export, thumbnails | PyAV, ffmpeg subprocess (`ClipInfo.writeInfo`, `Thumbnail`) |
| Storage | `ClipRepository` | SQLite clip index (clips + per-game spans) | sqlite3 |
| System | `Hotkey`, `SingleInstance`, `MasterCut.py` | pynput global hotkey, QLocalServer/QLockFile single-instance guard, entry point and platform factories | pynput, QtNetwork |
| Platforms | `LinuxX11/{Detection,WindowProvider,Shm,AudioDetection}`, `Windows/{Detection,WindowProvider,BufferEncoder,AudioDetection,AudioInput,CheckCapture}` | Real backends: python-xlib + XComposite + MIT-SHM, `pactl`/`parec`; Win32 ctypes, windows-capture, mss, winaudio, soundcard | X server, pulse/pipewire, Windows only libs |
| UI | `MainWindow`, `SystemTray`, `PickWindow`, `RunningConflict`, `AnimatedLogo`, `Common/Theme`, `Editor/*` (6), `Library`, `Settings/*` (8) | PySide6 widgets over generated `Templates/*` | QtMultimedia, renderer QThread in `AnimatedLogo`, `AudioLoader` / `ExportWorker` QThreads |

Main data flow: `Detection` picks the recorded window → `RecordingService` makes a `FrameSource` and starts `CaptureThread` →
`FrameComposer` converts to YUV420 → `Encoder` (ffmpeg, segment muxer, one PCM pipe per audio track fed by `AudioFeeder`) writes
`Buffer/buf_<session>_<n>.mkv` → Take Clip pins the newest chunks → `Clipper.assemble` (ffmpeg concat, stream copy, `MASTERCUT` tag) +
thumbnail → `ClipRepository.index` → `Library` → `Editor` (PyAV trim/gain export, Save / Save New).

### 2.2 Everything else

- `Tests/` seven files, about 1 000 lines (see 2.3).
- `README.md`, `structure.md`, `MasterCut-Plan.md` (product/engineering plan, already promises "pytest on Windows and Linux for each pull request").
- `run.sh`, `run.bat`, `install_desktop.sh`, `MasterCut.desktop`, `requirements.txt` (unpinned; Windows-only lines use environment markers).
- `scripts/create_issues.py` (GitHub issue generator), `tools/render_animation_frames.py` (Blender add-on), `Icon.blend`, two draw.io diagrams, 493 animation PNGs under `src/UI/Resources/Animation`.
- **No** `.github/`, no `pyproject.toml`/`pytest.ini`/`conftest.py`, no dev requirements, no coverage config, no lint config.

### 2.3 Existing tests and their real state

| File | Style | Result on a clean headless run | Notes |
|---|---|---|---|
| `test_buffer.py` | plain asserts | pass | Buffer, ClipInfo, gaps, ids, pins. Good base |
| `test_pyav_editor.py` | unittest | 2 pass, **1 abort** | Export/probe/decode tests are good. Widget test runs in a subprocess and dies with `SIGABRT` (`QThread: Destroyed while thread is still running`) |
| `test_ui_display.py` | unittest + Qt | **1 fail, then aborts the interpreter** | `test_logo_tracks_recording_signal` asserts `AppLogo.pixmap()` is not null, but `AnimatedLogo` now paints itself, so the assertion is stale. The failing test leaks a live `MainWindow`, which aborts the process and kills later tests |
| `test_windows_backend.py`, `test_windows_detection.py` | unittest + mocks | pass on Linux | Windows code is exercised through fake `windows_capture`/`winaudio` modules and a patched `sys.platform`; includes a full capture → clip → library → editor test |
| `test_shm.py` | unittest | pass; native tests need X | Skip without `DISPLAY`; on a dev machine they hit the real desktop |
| `test_av_sync.py` | plain pytest function | **fails here** (audio drifts 320 ms after a 3 s encoder stall; limit 100 ms) | 20 s of real time, depends on host ffmpeg. Needs triage: a real regression or a host effect |
| `test_detection.py` | manual script | not a test | Hooks a live X session; move out of the collected tree |

Pytest cannot currently import anything (`ModuleNotFoundError: No module named 'src'`): there is no `pythonpath` setting and the tests are written for `python -m Tests.x`.

### 2.4 Facts that shape the test design

1. **Global mutable state.** `CONFIG` is a module-level dict mutated in place; `Theme` keeps `_applied` and an `lru_cache`; `DEFAULT_STORAGE_ROOT` calls `Path.home()` at import time. Every test needs an autouse isolation fixture, and `HOME`/`XDG_*` must be redirected before `src` is first imported.
2. **Writes outside the test sandbox.** `Library` builds `ClipRepository(indexPath())` (user state dir), `Storage._onRoot` creates folders, `ReadWrite.save` writes the user's settings. All paths must be redirected.
3. **Qt thread teardown is fragile.** Verified: a `MainWindow` left alive when the interpreter exits aborts with `QThread: Destroyed while thread '' is still running` (the `AnimatedLogo` renderer thread). Calling `AppLogo._renderer.stop()` first exits cleanly. Both aborting tests above leak a window.
4. **Heavy reliance on external binaries.** `ffmpeg` is run as a subprocess by `Clipper`, `Thumbnail`, `ClipInfo.writeInfo` and `Encoder`; `pactl`/`parec` by the PulseAudio backend. CI must install ffmpeg; the pulse backend is tested through a fake `pactl` on `PATH`.
5. **Real-time behaviour.** `AudioFeeder`, `CaptureThread` and the encoder are clock driven. Tests need generous tolerances, short runs and a `timing` marker so they can be quarantined.
6. **Good seams already exist.** `FrameSource`, `WindowProvider`, `Detection` and `AudioDetection` are abstract base classes, so fakes are straightforward. `RecordingService` takes them by constructor. `Buffer` accepts a shared pin `Counter`. `ReadWrite.load/save` take a path.
7. **pynput needs an X display to import on Linux**, so run the whole suite under Xvfb (also required for the native X11 tests) and mock pynput in the `Hotkey` tests.

## 3. Strategy

Three layers, picked by what the code needs, not by the folder it lives in.

| Layer | Marker | Needs | Used for |
|---|---|---|---|
| Unit (data + function) | `unit` | Python only (some need ffmpeg) | Pydantic models, config IO, buffer/clipper/encoder logic, metadata, repository, detection logic, timeline math, command builders |
| Headless Qt | `qt` | `QApplication` on the `offscreen` platform, pytest-qt | Widgets, signals, dialogs, settings forms, tray menu, library table, editor controls |
| Integration | `integration` | Real ffmpeg, PyAV, sqlite, Xvfb | Encoder → buffer → clip → library → export chains, native X11 reads |

Extra markers: `x11` (auto-skip when no display or extension is missing), `ffmpeg` (auto-skip without the binary), `windows` (Windows backend tests, run with mocks on every OS),
`slow` / `timing` (real-time tests, nightly or manual only).

Principles:

- Fake the platform edge, keep the middle real: fakes for `FrameSource`, `WindowProvider`, `Detection`, `AudioDetection`, `pactl`, `pynput`; real ffmpeg, PyAV, sqlite and Pydantic.
- Table-driven tests for every matcher, converter and validator (`pytest.mark.parametrize`).
- No `time.sleep`: use `qtbot.waitUntil` / `waitSignal` with timeouts, or injected clocks (`Buffer.prune(now=...)` already does this).
- Characterise before refactoring: pin current behaviour in odd spots (see section 7) rather than guess intent.
- Each new test file is small and named after the module it covers.

## 4. Infrastructure to add (Phase 0)

### 4.1 Files

```
pyproject.toml            # tool config only: pytest + coverage (no packaging)
requirements-dev.txt      # -r requirements.txt + pytest, pytest-cov, pytest-qt, pytest-timeout, coverage>=7.6
.github/workflows/tests.yml
Tests/
  conftest.py
  support/{fakes.py, media.py}
  tools/function_coverage.py
  unit/        qt/        integration/        x11/        windows/        slow/        manual/
```

### 4.2 `pyproject.toml` (tool sections)

```toml
[tool.pytest.ini_options]
testpaths = ["Tests"]
pythonpath = ["."]
addopts = "-ra --strict-markers --import-mode=importlib --timeout=60"
qt_api = "pyside6"
markers = [
  "unit: pure Python tests",
  "qt: needs a QApplication (offscreen)",
  "integration: real ffmpeg / PyAV / sqlite",
  "x11: needs an X server with MIT-SHM and Composite",
  "ffmpeg: needs the ffmpeg binary",
  "windows: Windows backend, mocked, runs on any OS",
  "slow: real-time test, nightly only",
  "timing: sensitive to host speed",
]

[tool.coverage.run]
source = ["src"]
branch = true
omit = [
  "src/UI/Templates/*", "src/UI/Common/*.css.py", "src/UI/PatchTemplates.py",
  "src/Monitor.py", "src/Platforms/Windows/CheckCapture.py", "*/__init__.py",
]

[tool.coverage.report]
fail_under = 50          # ratchet with the milestones in section 9
show_missing = true
skip_empty = true
exclude_also = ["if __name__ == .__main__.:", "@abstractmethod", "raise NotImplementedError"]
```

`--import-mode=importlib` lets `Tests/` stay a directory of plain modules (no `__init__.py`) with repeated basenames across sub-folders, and keeps `python -m Tests...` working for old habits.

### 4.3 `Tests/conftest.py` responsibilities

1. **Environment, before `src` is imported:** `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")`; point `HOME`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_RUNTIME_DIR`, `APPDATA`, `LOCALAPPDATA` at a session temp dir.
2. **`isolated_config` (autouse):** deep-copy and restore `Config.CONFIG`; install a fresh `RecordingSettings(storage_root=tmp_path / "Videos")`; patch `ReadWrite.getConfigPath` to `tmp_path / "settings.json"`; reset `Theme._applied` and `Theme._bake.cache_clear()`.
3. **Qt teardown (autouse for `qt`):** after each test close every top-level widget, call `AppLogo._renderer.stop()` on any `MainWindow`, drain `QThreadPool`, `processEvents()`. This removes the abort in 2.3. A small production helper, `AnimatedLogo.shutdown()` called from `MainWindow.closeEvent`, would make this a one-liner (recommended in section 7).
4. **Marker assignment by folder** and auto-skip rules (`x11`, `ffmpeg`).
5. **Fixtures:** `settings_factory`, `chunk_dir` (the `_make` helper of `test_buffer`), `sample_video` / `sample_clip` (session scoped, built with PyAV: video + two audio streams titled `Game` and `Mic`, optional `MASTERCUT` tag; the generator already exists in `test_pyav_editor.py`), `fake_pactl` (executable script plus canned JSON on `PATH`), `fake_pynput` (module stub in `sys.modules`).

### 4.4 `Tests/support/fakes.py`

- `FakeFrameSource(frames, label)`: scripted `grab()` results, counts `open/close`.
- `FakeProvider(WindowProvider)`: settable `windows` and `displays`; returns `FakeFrameSource`.
- `FakeDetection(Detection)`: settable `focused` and `open_windows`; `hook/unhook` counters; helper `focus(info)` that calls `_onWindowEvent`.
- `FakeAudioDetection(AudioDetection)`: settable devices, streams, default output; `deviceSource/streamSource` return `AudioSource` with a `python -c` command.
- `FakeCapture(QThread)`: replaces `CaptureThread` in `RecordingService` tests (records `setSource` / `setAudioSources`, exposes `failed` / `audioState`), so service tests never start ffmpeg.

### 4.5 Fix the existing tests first

| Item | Action |
|---|---|
| Pytest import path | `pythonpath = ["."]` (above) |
| `test_logo_tracks_recording_signal` | Rewrite to assert `AppLogo._mode`, `AppLogo._fallback` and `window._logoIcon` instead of `AppLogo.pixmap()`; wrap in `try/finally` teardown (fixture does it) |
| `test_pyav_editor` widget subprocess | Run in-process under pytest-qt; delete the subprocess indirection; fixture teardown stops the logo renderer |
| `test_shm` | Keep the native class, add `@pytest.mark.x11`; move `ComposerTests` to `unit/test_frame_composer.py` |
| `test_av_sync` | Mark `slow` + `timing`, exclude from PR runs; triage the 320 ms drift separately (does it reproduce on ffmpeg 6.1, which the runner has, versus 8.x here?) |
| `test_detection.py` | Move to `Tests/manual/`, excluded by `testpaths` |
| `unittest.TestCase` classes | Leave in place (pytest runs them); convert opportunistically |

## 5. Test specifications by area

Notation: `now → target` is executed functions / total, from the baseline run and the plan.

### 5.1 Configuration and app config (Unit)

| Module | Now → target | Tests |
|---|---|---|
| `DataTypes/Window` | 2/2 | Parametrized matrix over `class / substring / glob / regex` × (title, class, executable) × case; empty fields ignored; invalid regex rejected; `strict=True` rejects non-str; `validate_assignment`; `extra="forbid"` |
| `DataTypes/AudioDevice`, `AudioInput`, `AudioOutput` | 0/5 → 5/5 | Same matrix against description / node name; `kind` and `type` tag; invalid regex; `SOURCE_KIND`; discriminated union round trip |
| `DataTypes/RecordingSettings` | 2/3 → 3/3 | Defaults; every `Literal` rejects off-list values; numeric bounds (`clip_delay_s` 0-60, `history_s` 60-7200, `chunk_s` 1-5, tint 0-1/0-2); `bufferDir/appClipsDir/exportDir`; unknown keys ignored; **drift guard**: `*_CHOICES` tuples equal the `Literal` arguments (the UI builds its combos from the tuples) |
| `Config/Config` | 3/9 → 7/9 | add/remove by identity (equal-valued rules stay distinct), `getEnabled*`, track order is preserved, lists are live (not copies), `CONFIG` object is never rebound |
| `Config/ReadWrite` | 0/3 → 3/3 | `getConfigPath` per platform (patched `sys.platform`/env); save→load round trip with windows + mixed In/Out audio; atomic write (patched `os.replace` raising leaves the old file and no `.tmp`); missing file returns False; invalid JSON, newer `version`, invalid regex, wrong types → `.bad` copy and `CONFIG` unchanged; partial file fills defaults |

### 5.2 Media, audio, video, export (Unit + Integration)

| Module | Now → target | Tests |
|---|---|---|
| `Media/ClipInfo` | 8/11 → 10/11 | `trimmed` (span clip/shift, `game` = last span, `other_detected` filtered, connected spans shifted, thumbnail cleared, new id); `games` ordering; `thumbnailPath` (set / missing file / none); `gaps` incl. nominal-end rule, overlap, unsorted input; `metadataArgs`; `newClipId` retries on collision (patch `secrets.choice`); `readInfo` on tagged, untagged, corrupt and non-media files; `writeInfo` round trip and failure leaves original untouched (ffmpeg) |
| `Media/Probe` | 1/1 | Names from `title`, fall back to `handler_name`; no video stream → `ValueError`; missing file → `av.error.FFmpegError`; fps default 30 |
| `Media/Audio` | 3/4 → 4/4 | `gainEnvelope` break semantics (value at the break belongs to the next segment); `_peaks` empty and large input (bins ≤ `PEAK_BINS`); `decodeAudioStream` output shape/rate, cancellation returns `None`; `durationMs` |
| `Media/Export` | 6/6 | Add: progress is monotonic and ends at 1.0; metadata written; GIF has no audio; odd dimensions rounded down to even; end ≤ start; same-file protection; destination preserved on failure (partly existing) |
| `Media/Thumbnail` | 0/3 → 3/3 | `isBlank` (black, non-black, corrupt); `pickSource` order middle → end → start, all-blank returns middle (patch `isBlank`); `makeThumbnail` never upscales and removes `.part` on failure (patch `subprocess.run`, plus one real-ffmpeg case) |
| `Storage/ClipRepository` | 6/7 → 7/7 | Schema is idempotent; `add` upsert; spans replaced; `index` with and without `ClipInfo`; zero duration → `ValueError`; filters by app and by day (fix `TZ`); newest/oldest ordering; `apps()` case-insensitive; cascade delete; `indexPath` per platform |

### 5.3 Recording pipeline (Unit + Integration)

| Module | Now → target | Tests |
|---|---|---|
| `Recorder/Buffer` | 8/9 → 9/9 | Keep existing; add: ignores non-matching names; `lastChunks` shorter than one chunk, session boundary stops the run; `clear` honours pins; `unpin` below zero; `ensure` |
| `Recorder/Clipper` | 3/3 | `safeName` table (unicode, trailing dots/spaces, 64 cap, empty → `Unknown`); `clipPath`; `assemble`: empty list → `ValueError`, success on real chunks, ffmpeg failure leaves no `.part` and no concat list, apostrophe in path is escaped |
| `Recorder/Encoder` | 1/9 → 6/9 | `canvasSize` (even, 16:9); `buildCommand` golden asserts for 720p/1080p, 30/60 fps, with/without audio slots, `wallclock` vs `samples` (flag present or absent), keyframe expression and `-g`, titles per audio stream, segment pattern; `Encoder` with a fake command: `write` true/false after death, `errorText` capture, `close` kills a stuck process after the timeout |
| `Recorder/AudioFeeder` | 0/10 → 6/10 | Real `os.pipe` and a `python -c` PCM source: byte count within ±5 % of real time, silence without a source, source switch, `onState(connected, time)` transitions, spawn failure then retry, `stop` closes the write end (EOF), `closePipe` idempotent. Mark `timing`, run ≤ 3 s each |
| `Recorder/Capture` | 5/12 → 7/12 | `FrameComposer` (extract from `test_shm`): letterbox position, black fill and chroma neutral, odd sizes, tiny frames (`max(2, ...)`), buffer reuse. `CaptureThread` with `FakeFrameSource` and a patched encoder: repeats the last frame when `grab()` is `None`, `setSource` closes the pending one and emits `sourceChanged`, `failed` emitted when the encoder dies, `setAudioSources` ignores a wrong length, clean stop closes everything |
| `Recorder/RecordingService` | 27/45 → 32/45 | See 5.3.1 |
| `Recorder/WindowProvider` | 0/10 → 0/10 | Dataclass/ABC only; `DisplayInfo.label` covered incidentally |
| `System/Hotkey` | 0/4 → 3/4 | Fake pynput: register succeeds, same hotkey is a no-op, parse error returns a message and keeps the previous listener, listener that does not run returns a message, `unregister` idempotent, `triggered` emitted when the callback fires |

#### 5.3.1 RecordingService (needs only `QCoreApplication`; uses `FakeCapture`, `FakeDetection`, `FakeProvider`, `FakeAudioDetection`)

- State machine: `setEnabled` starts/stops capture; recorded-window change swaps the source without restart; no recorded window stops capture; disabling does not stop a manual recording; `startManual`/`stopManual` emit `manualChanged` once; `statusChanged` text per transition.
- Restart rules: `applySettings` restarts only for `_RESTART_FIELDS`; `applyAudioLayout` restarts only when the name list changes; editing only a pattern pushes sources.
- Audio mapping: `_audioNames` (Game Audio first, then enabled rules in order, none without audio detection); `_audioSources`; `_gameSource` for a window stream, desktop default output, and the duplicate-rule silence case.
- Timeline math (pure, table-driven by setting `_timeline`, `_detected`, `_audioLogs` directly): `_spans` merging and clipping, `_buildInfo` (`game`, `other_detected`, ids, canvas size, fps), `_audioInfo` (connected at start, joins and leaves, window edges), `_logGame` / `_onMatchesChanged` horizon trimming.
- Safety: `_reserve` arithmetic; low disk (patched `shutil.disk_usage`) blocks, reports and `unblock` resumes; memory limit (patched `_memoryMb`); `_maintain` stops a manual window recording when the window disappears; capture failure schedules the retry timer.
- Clips: `takeClip` with real chunk files and a patched `Clipper.assemble`: waits for the chunk holding the cut, pins during the job, unpins on success and on failure, emits `clipSaved` / `errorOccurred`, `shutdown` waits for jobs. `ClipJob` thumbnail failure still saves the clip.

#### 5.3.2 Pipeline integration (real ffmpeg, no GUI)

1. `buildCommand` + real `Encoder` + `AudioFeeder` (lavfi tone) + synthetic YUV frames for about 5 s → `Buffer.chunks()` count, keyframe at each chunk boundary, audio stream titles → `Clipper.assemble` → `readInfo` → `probe` → `exportClip` → decode and compare.
2. A Linux twin of the Windows "take clip → library → editor" test, using `FakeFrameSource` through the real `CaptureThread` and `Encoder`.

### 5.4 Detection (Unit)

| Module | Now → target | Tests |
|---|---|---|
| `BackgroundDetection/Detection` (via `FakeDetection`) | 11/22 → 14/22 | Match precedence by rule order; focusing an unrelated window never changes the target; closing the target falls back to the most recently focused survivor; focusing another matched window switches target; exact signal payloads and ordering (`focusChanged`, `windowFocused`, `windowUnfocused`, `matchesChanged`, `targetChanged`); `setWindows` re-evaluates; `start`/`stop` idempotent (hook/unhook counts); polling timer through `qtbot.waitSignal`; `matchedRules` in rule order |
| `BackgroundDetection/AudioDetection` (via `FakeAudioDetection`) | 0/19 → 13/19 | Match requires the same kind; `deviceFor` by identity; `detectedRules` order; `devicesChanged` only on change, `refreshed` always; `streamFor` tiers (pid > executable > class), playing beats corked, `None` window; `setInterval` clamp; `start` idempotent; `defaultOutput` |
| `LinuxX11/AudioDetection` (fake `pactl` on `PATH`) | 0/8 → 7/8 | `.monitor` → `Out`, others `In`; sink-input parsing (bad pid, binary basename, corked); default sink lookup; missing binary, timeout and invalid JSON all return empty/None; `deviceSource`/`streamSource` command lines (`parec -d`, `--monitor-stream=<id>`, 48 kHz s16le) |
| `LinuxX11/Detection`, `WindowProvider`, `Shm` | 1/41 → 15/41 | Phase 0 effect of running the existing native tests under Xvfb (about +14 functions). New X11 detection tests are stretch (7) |
| `Windows/*` | 24/49 | Keep the existing mocked tests running everywhere (`windows` marker). Extend only in the stretch phase |

### 5.5 Settings and app configuration UI (headless Qt)

| Widget | Now → target | Tests (all via `qtbot`) |
|---|---|---|
| `Settings/WindowSetting` | 0/5 → 5/5 | Loads rule values; edit emits `edited` and updates the rule in place; invalid regex reverts widgets and emits nothing; unchanged values emit nothing; Delete emits the rule; `setState` sets/clears the `state` property |
| `Settings/WindowSettingsList` | 3/8 → 8/8 | Add/remove by identity (equal rules distinct); `setStates` red / yellow / none; `clear`; `setWindows`; signal pass-through |
| `Settings/AudioSetting`, `AudioSettingsList` | 0/5, 3/6 → 5/5, 6/6 | `SourceType` label from `kind`; edits and reverts; `setDetected` repolish; list ordering preserved |
| `Settings/Recording` | 6/9 → 8/9 | `qtToPynput` / `pynputToQt` tables (`Ctrl+Alt+C`, F-keys, `Ctrl++`, Return/Escape/Meta, empty) and round trip; every combo writes `CONFIG` and emits `changed`; invalid value reverts; `reload` is silent; double spin ranges equal the model's `ge`/`le` |
| `Settings/Storage` | 3/6 → 6/6 | Folder edit creates the directory and applies it; `mkdir` failure restores the field and shows a tooltip (patched `QToolTip`); Browse with patched `QFileDialog`; history minutes ↔ seconds; estimate text math |
| `Settings/Settings` | 1/5 → 5/5 | Existing Save/Load test, plus: Load without a file does nothing, `configLoaded` / `settingsChanged` fire, change writes the file |
| `Settings/AppConfigure` | 5/25 → 11/25 | `_detectionString` / `_audioString` per match type; add window rule from a recent entry or typed text; invalid regex shows a tooltip and adds nothing; audio rule kind inferred from selection or from a present matching device, otherwise rejected; delete; `addRecent` uniqueness, order, `MAX_RECENT` and own-pid skip; `setAudioDevices` keeps selection; `windowsChanged` / `audioChanged`; existing display-mode tests |

### 5.6 App shell UI (headless Qt)

| Widget | Now → target | Tests |
|---|---|---|
| `SystemTray` | 0/6 → 6/6 | Menu rebuild mirrors the Quick Actions buttons, skips disabled and `skip` entries; clicking an entry clicks its button; `setStatus` updates tooltip and the status line; `setRecording` swaps icon (compare `cacheKey`); `openWindow` calls `showNormal/raise_/activateWindow` (spies); only `Trigger` activation opens |
| `RunningConflict` | 0/2 → 2/2 | Each button maps to its `Choice`; `reject` → `EXIT`; `ask()` driven by `QTimer.singleShot(0, button.click)` |
| `PickWindow` | 0/8 → 7/8 | Fake provider: displays and windows listed; own pid excluded; filter hides entries but keeps headings; OK disabled until a selectable item; headings not selectable; double-click accepts; `chosen()` returns the right `PickResult`; Refresh |
| `UI/MainWindow` | 18/30 → 21/30 | Existing exit-confirm and shared Save/Load tests (fixed). Add: `expand`/`showHome` visibility and mouse-transparency flags; clicking a panel at home expands it, `Esc` returns; controls disabled without a service; `MasterCutEnabled` calls `service.setEnabled` and persists `monitoring_enabled`; Record Desktop warns once, second press stops; Record Pick with patched `PickWindow`; `_onManualChanged` button text/enable swap; `_applyHotkey` failure restores the previous hotkey; `_onError` suppressed while hidden with a tray; `_onClipSaved` status reset; logo mode follows `recordingChanged` |
| `UI/Common/Theme` | 9/10 → 10/10 | `loadStyleSheet` order (`QWidget` first); `tintNeutrals` (greys tinted, colours untouched, `color:` declarations skipped, alpha kept, brightness clamped); the four modes; `setRecordingTheme` idempotent and visible through `app.styleSheet()`; cache invalidation on tint change |
| `UI/AnimatedLogo` | 17/29 | No new targets. Keep the existing fixed test; add shutdown coverage only via the teardown helper |
| `UI/Library/Library` | 5/6 → 6/6 | Tmp `ClipRepository` with real tiny clips: app combo, date filter, sort (Name, Length, Size), descending toggle, missing file marked `(missing)`, double-click emits `openRequested(path)`, `indexFile` swallows errors, `discover()` indexes `Apps/` and `Exports/` once (mtime/size stamp) |

### 5.7 Editor (headless Qt, trimmed scope)

| Widget | Now → target | Tests |
|---|---|---|
| `Editor/VideoTrack` | 4/24 → 7/24 | `setDuration` clamps start/end; `_toX` ↔ `_toMs` inverse within 1 px; drag start/end tabs with `QTest.mouseMove/Press` emits `startChanged/endChanged` and keeps order; click seeks; `setClampPlayhead`; `grab()` smoke test for paint |
| `Editor/AudioTrack` | 0/36 → 6/36 | `mapRange`, `volumeColor`; `addBreak`/`removeBreak` keep `breaksMs` sorted and `volumes` length = breaks + 1; wheel adjust clamps to `MIN_VOLUME..1`; `setMuted` and `snapshot()` → `TrackSettings`; `setDisconnected` + `grab()` smoke with data and peaks |
| `Editor/AudioTracks` | 5/9 → 6/9 | `setStreams` hides tracks that never had a device; `visibleTracks`; `setStreamData` routes by index; region propagation |
| `Editor/AudioMixer` | 5/15 → 6/15 | `MixerDevice.mix`: per-segment gain, mute, clipping, multi-track sum, cursor advance. Patch `QAudioSink`/`QMediaDevices` (no sound card in CI) |
| `Editor/VideoPlayer` | 4/10 → 5/10 | Patched `QMediaPlayer`: `load`, `seek`, `toggle`, signal forwarding |
| `Editor/Editor` | 10/34 → 14/34 | Real clip fixture, run in-process: `loadFile` enables buttons after `AudioLoader` finishes; `_exportName`; `_isManaged` (inside / outside `Clips`); `exportCurrent` adds the missing extension; `saveNew` writes `Clips/Exports/Clip_<name>_<ID>`; `saveClip` refuses outside the managed folder and asks before replacing; `_buildInfo` carries trimmed metadata and kept tracks; failure shows a warning; muted track excluded (existing); `shutdown` joins threads |

## 6. Intentionally left thin (and why)

| Area | Reason |
|---|---|
| `Editor/AudioTrack` and `VideoTrack` painting and mouse details | Large, pixel-driven; smoke tests only. High cost for low defect yield |
| `AnimatedLogo` (29 functions) | Image compositing and timing; keep existing coverage, fix teardown |
| `SingleInstance`, `MasterCut.py` (`main`, argparse, factories), `Monitor.py` | Process-level wiring; stretch items (section 9, Phase 4) |
| `LinuxX11/Detection`, most of `LinuxX11/WindowProvider` | Need a live X server and EWMH properties; only the existing native tests run, under Xvfb |
| Windows backend beyond the existing mocks | Needs a Windows machine; the README already states live qualification is manual |
| `RecordingService._memoryMb`, `/proc` parsing | Platform specific; covered only through patched values |

## 7. Production-code changes worth proposing (optional, small)

None are required for the plan; each removes a test workaround.

1. `AnimatedLogo.shutdown()` that stops the renderer thread, called from `MainWindow.closeEvent` and `QApplication.aboutToQuit`. Fixes the verified abort-on-destroy and lets fixtures clean up in one call.
2. `RecordingService(..., captureFactory=CaptureThread)` to avoid monkeypatching the class.
3. `Library(repository=None)` constructor argument instead of overwriting `.repository` after creation.
4. Optional `Hotkey(backend=None)` seam for pynput.
5. Behaviours worth pinning with characterization tests before anyone changes them: `Detection.isWindowFocused` uses `==` while the rest of the code uses identity for rules; `ClipRepository.add` keeps old spans when called with an empty span list; `Clipper.assemble` writes the concat list with `delete=False` and removes it in `finally`.

## 8. Planned coverage budget

Totals from the baseline run versus the plan (functions executed / in scope):

| Area | Baseline | Target |
|---|---|---|
| Configuration + DataTypes | 7 / 22 | 20 / 22 |
| Media + Storage | 24 / 32 | 31 / 32 |
| Recorder + Hotkey | 44 / 102 | 66 / 102 |
| Detection (base classes + Pulse backend) | 11 / 49 | 34 / 49 |
| LinuxX11 native (Detection, WindowProvider, Shm) | 1 / 41 | 15 / 41 |
| Windows backend | 24 / 47 | 24 / 47 |
| Settings UI | 21 / 69 | 54 / 69 |
| App shell UI (main window, tray, pick, conflict, theme, logo, library) | 49 / 91 | 69 / 91 |
| Editor | 28 / 128 | 44 / 128 |
| SingleInstance, MasterCut | 0 / 15 | 0 / 15 |
| **Total (excluding Monitor, CheckCapture, PatchTemplates)** | **209 / 596 (35 %)** | **357 / 596 (60 %)** |

The seven modules still at zero after the plan are `SingleInstance`, `MasterCut`, `Monitor`, `CheckCapture`, `PatchTemplates`, `LinuxX11/Detection` and `Recorder/WindowProvider` (abstract base).

## 9. Phases and milestones

| Phase | Work | Effort | Functions after | CI gate (line / function) |
|---|---|---|---|---|
| **0 Foundations** | `pyproject.toml`, dev requirements, `conftest.py`, fakes, fix the stale test and aborting tests, reorganize folders, workflow with Xvfb, `slow` job. Re-enabled native X11 tests add about 14 functions | 1 day | ≈ 223 (37 %) | 45 % / 35 % |
| **1 Core data + function tests** | 5.1, 5.2, 5.3 (without the service), 5.4 (base classes, Pulse), Hotkey, pipeline integration | 3 days | ≈ 283 (47 %) | 50 % / 45 % |
| **2 Qt widgets + service** | 5.3.1 `RecordingService`, 5.5 settings, 5.6 app shell, Library | 3-4 days | ≈ 341 (57 %) | 55 % / 55 % |
| **3 Editor** | 5.7 | 2 days | ≈ 357 (60 %) | 58 % / 58 % |
| **4 Stretch** | Windows CI job, `SingleInstance` (about 8 functions), `MasterCut.py` factories and `--doctor` (about 3), X11 detection with synthetic EWMH properties (about 7), `.ui` ↔ `Templates/*.py` drift check | 2 days | up to ≈ 375 (63 %) | raise gates by hand |

Ratchet rule: after each phase set `fail_under` and the function gate to the number reached minus 2 points, then never lower them.

Rough size: about 150 test cases in Phase 1, 120 in Phase 2, 50 in Phase 3, many of them parametrized rows.

## 10. GitHub Actions

### 10.1 Layout

| Job | Runs on | When | Purpose |
|---|---|---|---|
| `linux` | `ubuntu-24.04`, Python 3.12 | every push to `main` and every PR | Full suite except `slow`, under Xvfb, with coverage, gating |
| `windows` | `windows-latest`, Python 3.12 | PRs, **non-blocking** until stable (Phase 4) | `unit`, `qt` and `windows` markers with offscreen Qt; Windows-only packages are faked by the tests, so only core requirements are installed |
| `slow` | `ubuntu-24.04` | nightly cron and manual dispatch | `-m slow`: A/V sync stall test and other real-time checks |

Python 3.12 matches the README for Linux; add 3.13 to the Windows matrix later (the README allows 3.12 and 3.13).
Make `linux` a required status check in the branch protection rules of `main`.

### 10.2 `.github/workflows/tests.yml`

```yaml
name: tests

on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:
  schedule:
    - cron: "17 3 * * *"

concurrency:
  group: tests-${{ github.ref }}
  cancel-in-progress: true

permissions:
  contents: read

env:
  QT_QPA_PLATFORM: offscreen
  PYTHONUNBUFFERED: "1"
  PIP_DISABLE_PIP_VERSION_CHECK: "1"

jobs:
  linux:
    if: github.event_name != 'schedule'
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements*.txt
      - name: System packages
        run: |
          sudo apt-get update
          sudo apt-get install -y --no-install-recommends \
            ffmpeg xvfb x11-utils \
            libegl1 libgl1 libglib2.0-0 libfontconfig1 libdbus-1-3 \
            libxkbcommon0 libxkbcommon-x11-0 libasound2t64 libpulse0 \
            libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
            libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1
      - name: Python packages
        run: pip install -r requirements-dev.txt
      - name: Tool versions
        run: |
          ffmpeg -version | head -n 1
          python -c "import av, PySide6; print('PyAV', av.__version__, 'PySide6', PySide6.__version__)"
      - name: Tests
        run: >
          xvfb-run -a -s "-screen 0 1280x1024x24 +extension Composite"
          python -m pytest -m "not slow"
          --cov --cov-report=term-missing:skip-covered
          --cov-report=json:coverage.json --cov-report=xml
          --junitxml=junit.xml
      - name: Function and module coverage gate
        run: |
          set -o pipefail
          python Tests/tools/function_coverage.py coverage.json --min-functions 35 --min-modules 20 | tee -a "$GITHUB_STEP_SUMMARY"
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: linux-test-results
          path: |
            junit.xml
            coverage.xml
            coverage.json

  windows:
    if: github.event_name != 'schedule'
    runs-on: windows-latest
    continue-on-error: true
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements*.txt
      - name: Install FFmpeg
        run: choco install ffmpeg -y --no-progress
      - name: Python packages
        run: pip install PySide6 pydantic av numpy pynput psutil pytest pytest-cov pytest-qt pytest-timeout "coverage>=7.6"
      - name: Tests
        run: python -m pytest -m "(unit or qt or windows) and not x11 and not slow" --cov --cov-report=term

  slow:
    if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: requirements*.txt
      - name: System packages
        run: sudo apt-get update && sudo apt-get install -y --no-install-recommends ffmpeg xvfb libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0
      - run: pip install -r requirements-dev.txt
      - run: xvfb-run -a python -m pytest -m slow --timeout=180 -p no:cacheprovider
```

Notes:

- The Windows job only selects the OS-neutral markers; tests that need ffmpeg-specific behaviour keep the `ffmpeg` marker and skip themselves if the Chocolatey build lacks an encoder.
- `windows-capture`, `sinary-winaudio`, `SoundCard`, `mss` are not installed: the existing tests inject fake modules, and `requirements.txt` already limits them to `win32`.
- Pin action major versions as shown or, better, pin by commit SHA once the workflow settles; bump to the current majors when writing the file.
- If `libx264` or `aac` is missing from the runner's ffmpeg, install `ffmpeg` from apt (Ubuntu's build includes both); the Windows job should check `ffmpeg -encoders` once.
- Cache key already covers `requirements.txt` and `requirements-dev.txt` through the glob.

### 10.3 Function and module coverage gate (`Tests/tools/function_coverage.py`, about 30 lines)

```python
import json, sys

path, minFunctions, minModules = sys.argv[1], float(sys.argv[3]), float(sys.argv[5])  # <file> --min-functions N --min-modules N
total = hit = modules = solid = 0
for f in json.load(open(path))["files"].values():
    funcs = [fn for name, fn in f["functions"].items() if name]
    if not funcs:
        continue
    executed = sum(fn["summary"]["covered_lines"] > 0 for fn in funcs)
    total, hit, modules = total + len(funcs), hit + executed, modules + 1
    solid += executed / len(funcs) >= 0.7
print(f"functions: {hit}/{total} ({100 * hit / total:.1f} %)")
print(f"modules with >= 70 % of functions executed: {solid}/{modules}")
sys.exit(int(100 * hit / total < minFunctions or 100 * solid / modules < minModules))
```

(Use `argparse` in the real file; the sketch shows the logic.) The gate values in the workflow are percentages, so the first milestone uses `--min-functions 35 --min-modules 20`.

It prints the two lines above and exits non-zero below `--min-functions` / `--min-modules`.
Coverage's JSON report already honours the `omit` list, so the denominators match section 1.

### 10.4 Other CI notes

- Everything runs under `xvfb-run` because `pynput` and `python-xlib` need a `DISPLAY`; Qt still uses `offscreen` through the environment.
- MIT-SHM and Composite are available in Xvfb; the X11 tests skip themselves if the server lacks them, so a runner change never turns the job red for the wrong reason.
- PulseAudio/PipeWire are not needed: `pactl` is faked, and `QMediaPlayer`/`QAudioSink` are patched.
- Optional later: upload coverage to Codecov, post the function table as a PR comment, add `ruff` as a non-blocking step (the product plan promises linting).

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Real-time tests flake on shared runners | Only `AudioFeeder`/capture tests are clock based; ±5-10 % tolerances, short runs, `timing` marker, `pytest-timeout`; nightly `slow` job for the long ones |
| Qt thread teardown aborts the interpreter | Autouse teardown fixture (3 in 4.3) and the proposed `AnimatedLogo.shutdown()` |
| ffmpeg version differences (runner has 6.1, the dev machine 8.x; the command comment already mentions an ffmpeg 8 audio-drop issue) | Golden command tests assert arguments, not output bytes; integration tests assert structure (streams, titles, keyframes), not timing; log `ffmpeg -version` in CI |
| `test_av_sync` fails on the dev machine today | Quarantined as `slow`; triage on ffmpeg 6.1 and 8.x; if it reproduces, it is a product bug, not a test problem |
| Tests write into the real home directory | Session-wide `HOME`/`XDG_*` redirection before import, plus per-test `CONFIG` snapshot and path patches |
| Coverage misses code run on `QThread` workers | Check the first run that `ClipJob.run`, `CaptureThread.run` and `AudioLoader.run` lines are reported; if not, set `concurrency = ["thread"]` in `[tool.coverage.run]` and unit-test the worker bodies directly |
| Windows job unstable | Start non-blocking, install only core packages, promote to required after two clean weeks |
| Suite runtime creeps up | Budget: unit under 60 s, Qt under 90 s, integration under 90 s in CI; session-scoped media fixtures; track `--durations=15` in the job log |

## 12. Definition of done

- A fresh clone passes `pip install -r requirements-dev.txt && xvfb-run pytest -m "not slow"` locally on Linux, and the same in the `linux` job, in under 5 minutes.
- Function coverage ≥ 57 % and module coverage ≥ 60 % as reported by the CI summary; line coverage gate at 58 %.
- No test touches the real home directory, real settings, real clip index or the real X desktop.
- No test leaves a thread or a window alive (no abort at interpreter exit).
- `README.md` "Develop" section replaced with the pytest, marker and coverage commands; `structure.md` lists the new test folders.
- `MasterCut-Plan.md` test section references this file.
