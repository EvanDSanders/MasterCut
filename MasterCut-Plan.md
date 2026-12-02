# MasterCut engineering plan

**Capstone design review · 17 November 2026 · Proposed baseline**

MasterCut lets a player save the moment that just happened. Once the player enables monitoring and selects a game, MasterCut buffers its window and selected audio. A global shortcut saves the last 30 seconds by default. The player can find the clip by game, trim it, and export a local MP4. A presenter can also start a desktop recording from the tray.

**Team:** Evan Sanders, project lead and Linux implementation. Cosmo House, Windows implementation. The first release targets Windows and Linux/X11. The first milestone is a playable capture on each platform. No native capture, benchmark or installer result is claimed in this plan.

## First release decisions

| Topic | Working decision and effect |
|---|---|
| Replay length | Retain the annotated 30-second default. Offer 15, 30, 60 and 180 seconds. A three-minute clip is an option. |
| Long history | Keep one hour of browsable rolling history by default, configurable up to two hours. The clip shortcut saves 30 seconds by default. Continuous manual recording remains available. |
| Focus | Follow the most recently focused eligible app. An unrelated foreground window never becomes the capture source automatically. Preserve app transitions in a saved interval. |
| Lifecycle | Closing or minimizing the UI keeps the tray and the current capture active. Offer “Start MasterCut when I sign in” as an opt-in during Windows installation. A tray Quit command is still open. |
| Sharing and editing | Preview, trim, select audio and export locally. Defer web posting, automatic event detection, OCR and full timeline editing. |
| Product boundaries | PySide6 UI, isolated native recording worker, libobs preferred, FFmpeg for media processing. Bundle Python and the application dependencies. Setup may download FFmpeg if it cannot be included. The packaging tool is still a technical choice. |

The 30-second default, focused-target rule, continuous MKV buffer and single-instance rule come from the supplied plans. The team confirmed retention, audio fallback, X11 demo scope, Windows startup, cross-game visibility, dependency packaging and performance targets. Recovery policies remain design proposals. Dates in the schedule are relative to kickoff.

## User requirements

| ID | User outcome and acceptance demonstration | Related implementation |
|---|---|---|
| UR-01 | Start desktop recording on demand. Choose a display, record a marked event and open the resulting file. | FR-02, FR-08 |
| UR-02 | Choose which apps can trigger recording. Add A and leave B unlisted. Only A starts automatic capture. | FR-01, FR-06 |
| UR-03 | Configure a detected app. Disable an existing entry, relaunch and verify its setting persists. | FR-05, FR-06 |
| UR-04 | Save recent play with a button or shortcut. Both entry points save an independently playable clip. | FR-03, FR-07 |
| UR-05 | Use the tray to reopen MasterCut, take a clip and control recording. Exercise all three while the main window is hidden. | FR-03, FR-08 |
| UR-06 | Choose one or more audio sources. Select the app and mic, export each track individually and verify its distinct test signal. | FR-09, FR-11 |

## Functional requirements

| ID | Required behavior | Acceptance check |
|---|---|---|
| FR-01 | Start automatic recording for an enabled tracked application when monitoring is armed. | Launch and focus A. Its first marked event after recording begins is present without a manual Start. Launching only unlisted B leaves capture idle. |
| FR-02 | Record a selected display on demand. | Pick display 2 on a two-display system. Only its marker appears. Stop finalizes the MKV. |
| FR-03 | Keep browsable on-disk history across tracked games, one hour by default and up to two hours. Save the interval ending at the shortcut trigger, 30 seconds by default. | After warm-up, save twice two seconds apart during motion. Both clips match their trigger markers within one frame. A cold buffer saves the available interval and reports its length. |
| FR-04 | Preview, seek and select an in/out interval before export. | Trim a marked 10-second input to seconds 2–7. Export lasts 5 seconds within one output frame. Original checksum stays the same. |
| FR-05 | Capture one target at a time and log eligible target changes by media time. | Focus A, then B, then an unlisted app. A clip spanning the switch shows A then B, and is discoverable under both. No pixels from the unlisted app enter automatic capture. |
| FR-06 | List running apps, browse for an executable and persist per-app enablement. | Add by each method. Remove one and disable the other. Relaunch and verify both choices. Match executable identity across changed process IDs. |
| FR-07 | Register a configurable global shortcut for the same save command used by UI and tray. | Press with another app focused. A conflicting replacement shows an error and preserves the prior shortcut. |
| FR-08 | Provide manual Start/Pause/Resume/Stop and close-to-tray. Windows setup offers opt-in login startup. | Pause a manual recording during a marked interval. It is absent on playback. Pause monitoring ends buffering. Install with and without the startup option. Only the opted-in installation launches at sign-in. |
| FR-09 | Isolate supported application audio and optionally record additional chosen sources on separate tracks. | Play different tones in A and unrelated B, speak into the mic and save A. Only A's tone appears on the app track. Disable isolation. Verify system audio is captured only after the user enables the fallback. |
| FR-10 | Index a single clip under every included app and filter by app and date. | Save across A/B, filter for each game and for the capture date. All matching views open the same clip ID. |
| FR-11 | Import supported MKV/MP4, trim, select export tracks and export a new MP4. | Import known samples, export with one of two tracks enabled and verify streams and timestamps. A name collision creates a unique output or prompts for a new name. |
| FR-12 | Persist history duration independently of shortcut clip length, frame rate, quality, storage roots and memory budget. | Save valid settings, restart and read them back. Reject unsupported combinations and keep the last valid values. |
| FR-13 | Warn on low space, report codec/device failures and preserve finalized clips. | Fill a test volume, remove an input and request an absent encoder separately. Show the failed operation and recovery choice. Previously saved files still play. |
| FR-14 | Require explicit capture activation and show the active source and state in the UI and tray. | First launch stays idle. Cancel display permission, pause monitoring and quit in turn. No new frames persist following each stop. |

## Quality and operating constraints

| ID | Constraint | Acceptance check |
|---|---|---|
| NFR-01 | MasterCut and its helpers together stay within 4 GB RAM. | Sample summed Windows private working set or Linux PSS every second through the load test below. Peak ≤4,000 MB, including FFmpeg during a save. Record OS and metric. |
| NFR-02 | Writes remain within approved install, settings, state, cache, media and export roots, plus declared OS integration entries. | Diff before and after install, capture, export, quit and uninstall on a fresh profile. Follow resolved paths. A redirected cache link outside its root is rejected. |
| NFR-03 | Live footage is recorded as MKV under the configured buffer root. | Probe three successive finalized chunks and a saved clip. Each is Matroska and decodes from its start. |
| NFR-04 | Only one MasterCut instance controls recording per user session. | Launch twice concurrently. Exactly one worker and shortcut remain. A subsequent launch succeeds after Quit or a crash. |
| NFR-05 | Maintain usable recording performance during saves. | At 1080p30, average total CPU use <15% of machine capacity, frame loss <1%, and playable 30-second clip saves <5 s each. Log acknowledgment latency separately. |
| NFR-06 | Deliver the same core workflow on Windows and X11 without running the OBS Studio application. | On each clean test OS, install the bundled app, capture, save, trim, export and uninstall. Close OBS before testing. Record dependency inventory and output probes. |
| NFR-07 | Keep capture, export and UI separately replaceable. | Run the service tests against a fake recorder without Qt or libobs. Inject a worker crash and complete a later save after explicit recovery. |
| NFR-08 | Produce decodable video with correctly timed audio. | Baseline preset: H.264 1920×1080, 30 fps, 8 Mb/s nominal video, AAC 48 kHz. Check codec, size and rate; inspect moving text and a flash/clap at start and end. A/V offset ≤100 ms. |

**Benchmark protocol.** Use one recorded configuration per OS. Record CPU, GPU, driver, encoder, disk, OS build, X11 desktop and audio server. Run a repeatable moving scene for 15 minutes after 60 seconds of warm-up. Trigger 20 saves, including overlap. Compute p95 by nearest rank. Compare against the same scene without capture and report game frame-time p95 alongside capture losses. Collect rates at 1 Hz. Repeat on HDD and document a supported preset or limitation. Record every save time and the maximum to check the five-second limit. Results await measurement.

**Settings bounds proposed for testing.** Offer 720p and 1080p, 30 and 60 fps, nominal video presets of 4, 8 and 12 Mb/s, and memory ceilings of 1, 2 or 4 GB. Advertise only combinations the backend can initialize. Refuse a profile that exceeds its selected budget. Nominal bitrate is an encoder setting; motion affects measured output.

## Capture and storage design

```mermaid
flowchart TD
    ui["PySide6 UI, tray and hotkey"] --> service["Recording service"]
    detect["Windows or X11 focus detection"] --> service
    service --> worker["libobs capture worker"]
    worker --> buffer["MKV segments and pinned intervals"]
    buffer --> assembler["Clip assembler"]
    assembler --> repo["SQLite index and app associations"]
    assembler --> clip["Saved MKV"]
    clip --> exportMedia["FFmpeg export"]
```

**Target transitions.** Automatic capture begins when an eligible app is focused. On Alt+Tab to unlisted software, keep the prior eligible source only while its frames remain available. If minimized capture stops yielding valid frames, close the segment and show “Waiting for game”. Resume on valid source frames. On target exit, choose the most recently focused surviving eligible target or wait. Tag gaps explicitly. Never substitute display capture. Manual desktop capture requires explicit selection and suspends automatic capture until Stop.

**Buffer arithmetic.** Aim for two-second independently decodable MKV segments. At duration D and segment length S, reserve at least ceil(D/S) + 2 segment slots before accounting for pinned saves. For one hour this is 1,802 slots; two hours requires 3,602. The shortcut interval controls which segments to save. Expire by recorded timestamps, not slot count. Use session and sequence IDs so a slow or overlapping save cannot alias a new segment.

**Save transaction.** Snapshot trigger time, target transitions and audio selection under one lock. Pin every intersecting segment, including the active tail. Finalize that tail at a clean boundary while capture proceeds. Assemble using FFmpeg, normalize timestamps and re-encode boundary frames when exact cuts require it. Verify output, atomically rename a same-volume temporary file, commit metadata, then release pins. On failure release pins and report the error. A retry with the same request ID returns the committed clip. On restart reconcile a published file with its pending journal before removing owned scratch data.

**Disk budget.** Estimate bytes as combined bitrate × seconds ÷ 8, plus container and pending-save overhead. At 8 Mb/s video alone, 30 s costs about 30 MB, an hour 3.6 GB and two hours 7.2 GB. Continuous writing at that rate totals about 86.4 GB/day. Show the estimate, configurable buffer location and available space before arming. Proposed low-space reserve is the larger of 512 MB or twice one clip estimate. Bound pending saves at two. Reject a third visibly. Stop cleanly if capacity runs out; preserve completed media.

**First-release history test (ADD-09).** On a fresh profile verify a 60-minute history setting and a 30-second shortcut. Set history to 120 minutes, record marked events across two games for over two hours, browse to an early retained event and export it. Verify older footage expires in order, and the shortcut still saves the most recent 30 seconds.

## Library, lifecycle and privacy

```mermaid
flowchart TD
    tray["Tray with state and active source"] -->|Open| main["Main window"]
    main -->|Close| tray
    tray --> controls["Save clip, record desktop, pause, resume, stop"]
    main --> library["Library with app and date filters"]
    main --> settings["Settings for apps, audio, shortcut, startup, history, clip duration, FPS, quality and paths"]
    library --> editor["Editor with preview, in/out points, audio tracks and MP4 export"]
```

**One recording, several games.** Publish the MKV under `Clips/Apps/<current-game>/` using a sanitized app name and a collision-checked clip ID. SQLite stores Clip(id, relative_path, created_utc, duration), App(id, executable_identity), and ClipApp(clip_id, app_id, start_ms, end_ms) for each captured span. A clip can return to the same app multiple times. Index app and date for filtering. The database provides cross-app visibility even when symbolic links are unavailable. Windows shortcuts may be added if viable. Every library view works without them. On move, update the canonical path and rebuild links. Delete requires confirmation and removes the owned original, index entries and owned links. External moves mark a clip missing and offer Locate.

**Proposed path contract.** Use a per-user install under %LOCALAPPDATA%/Programs/MasterCut on Windows and ~/.local/opt/MasterCut on Linux. Store settings.json in %APPDATA%/MasterCut or XDG_CONFIG_HOME/MasterCut; store SQLite and logs in %LOCALAPPDATA%/MasterCut/State or XDG_STATE_HOME/MasterCut; store buffer and working files in the chosen cache root. Defaults are %LOCALAPPDATA%/MasterCut/Cache and XDG_CACHE_HOME/MasterCut. Linux fallbacks are ~/.config, ~/.local/state and ~/.cache. Use the chosen media root for Clips/Apps and Clips/Exported. Show all resolved paths before applying. Import reads the selected file; export writes to an explicitly chosen destination.

**OS integration and cleanup.** Own one named session lock, per-user desktop/menu entry and, only on opt-in, one Windows per-user startup entry selected during setup. Enumerate these in the install manifest. Orderly shutdown closes segments and releases resources. After a crash, validate the session manifest and discard abandoned owned buffer files after save reconciliation. Uninstall removes owned program files, integration entries and transient buffers. Show settings and library paths, preserve saved media by default and require separate confirmation for erasure.

**Privacy behavior.** Monitoring, microphone and login startup default off. Manual desktop recording warns that notifications and other windows can be visible. Show recording and pause states even while the main window is hidden. Stop on session lock, clear the unsaved buffer and require rearming after unlock. App identity and media timestamps suffice for switch history. Omit titles, typed keys and audio content from diagnostic logs. Store media locally.

## Canonical source layout

Use a single src tree and keep the team's module groups. Paths below are relative to src/. The editable diagrams in design/ describe this layout; original sketches live in sources/.

| Module or path | Ownership boundary |
|---|---|
| MasterCut.py | Assemble services, session lock, structured logging, worker startup and graceful shutdown. |
| Configuration/DataTypes/ | AudioDevice, AudioInput, AudioOutput, VideoInput, AppTarget and WindowInfo. Persist executable identity; keep runtime handles transient. |
| Configuration/Config/ | Config.py validates defaults, capability limits and budgets. ReadWrite.py atomically replaces versioned JSON and preserves the last valid configuration on error. |
| BackgroundDetection/ | WindowDiscovery.py declares list/focus operations. Detection.py applies the tracked-target policy and emits transitions. |
| Recorder/ | RecordingService.py owns recording state and validates commands. Worker.py isolates native failures. OBS.py owns runtime and encoders. WindowProvider.py defines capture-source binding. Buffer.py owns time intervals, pins and eviction. |
| Media/ and Storage/ | ClipAssembler.py publishes replay saves. Export.py trims and remuxes. ClipRepository.py owns SQLite and app associations. StorageManager.py owns allowed roots, quotas and recovery. |
| Platforms/Windows/ and Platforms/LinuxX11/ | Each implements discovery, source binding, audio routing and System.py for hotkeys, instance lock and login startup. One shared capability report drives UI choices. |
| UI/ | MainWindow.py, Common/Tray.py, Settings/, Library/ and Editor/ with VideoPlayer, VideoTrack and AudioTrack. Keep styles in Common/styles.qss and icons in Resources/Icons/. |
| setup/ and tests/ at repository root | Install manifests, dependency inventory, deterministic unit fixtures and native smoke-test procedures. |

**Worker contract.** Initialize, SelectTarget, Start, SaveInterval, Pause, Stop and Shutdown carry request IDs. Responses include state, timestamps, result path or error code. A timeout moves the UI into recovery and leaves completed media accessible. Only the worker loads native capture libraries. The UI and global shortcut call the same RecordingService save operation.

## Platform proofs and fallback decisions

| Risk and owner | Experiment and decision rule |
|---|---|
| Windows binding and package · Cosmo | Pin libobs version, architecture and plugins. In a new Windows profile initialize and shut down 10 times, capture window and display with OBS closed, then repeat through the worker. Record missing modules. If the binding alone fails, compare a thin native worker against ctypes before changing backends. |
| Linux/X11 capture · Evan | On the named X11 desktop enumerate windows, select by app identity, follow focus, minimize, restore, save twice and decode both clips. Test the global shortcut with another app focused and report conflicts. Verify a usable tray on the target desktop. |
| Audio isolation · both | Test Windows process audio and a PipeWire/PulseAudio-compatible per-app routing implementation on the chosen Linux host. Play two tagged tones plus a mic cue. Inspect separate streams. If isolation fails, mark app audio unavailable, offer the user system audio. Verify that declining leaves system audio disabled and accepting captures the device mix. |
| Wayland · Evan | X11 satisfies the Linux demo requirement. Wayland can be evaluated after the demo. |
| Hotkeys and startup · platform owners | Prefer RegisterHotKey on Windows and X11 key grabs on X11. Test conflict, layout change, rebind and unregister. Start with login off. Enabling or disabling creates or removes exactly one owned entry. |
| Backend choice · both | Compare libobs against FFmpeg gdigrab/x11grab with the same moving scene. Measure source isolation, timing, audio separation, CPU and dependencies. FFmpeg display capture is a candidate for explicit desktop mode. An obs-websocket route requires a running OBS instance and fails NFR-06 for this release. |
| Redistribution · Evan coordinates | Inventory exact libobs, plugins, Qt, FFmpeg build options and codecs. Record versions, licenses, notices, applicable source delivery and build instructions before distributing. Review bundled build terms with the project supervisor if unclear. |
| Storage and aliases · Cosmo | Run the overlapping-save and crash cases on SSD and HDD. Test a volume lacking symlinks, revoked write permission and a moved clip. Gate a preset on timing results. Always support index-only associations. |

Engineering references: [OBS Core API](https://docs.obsproject.com/reference-core), [OBS license](https://github.com/obsproject/obs-studio/blob/master/COPYING), [FFmpeg devices](https://ffmpeg.org/ffmpeg-devices.html), [FFmpeg licensing](https://ffmpeg.org/legal.html), [ScreenCast portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html).

## Delivery schedule and verification

| Week | Work split | Exit evidence |
|---|---|---|
| 1 · Capture proof | Cosmo tests Windows native loading. Evan tests Linux/X11 source discovery and capture. Both try isolated audio. | One playable MKV per OS, encoder and audio inventory, known failures, backend choice recorded. |
| 2 · Replay and recovery | Cosmo owns worker IPC and save transactions. Evan owns segment retention, timestamps and fixture generation. | One-hour default and two-hour rollover test, overlapping clips, marked intervals, crash/restart and low-space results. |
| 3 · Controls and detection | Each owner implements local focus, hotkeys and startup. Evan owns shared detection policy. Cosmo integrates tray and service state. | A→B→unlisted replay, single instance, consent, login, close-to-tray and pause demos on both OSes; Windows startup opt-in test. |
| 4 · Library and editor | Evan owns metadata and filtering. Cosmo owns preview, trim and audio export. Each reviews the other's integration. | Same clip appears under both games. Trim and selected-track export pass. Imported original checksum preserved. |
| 5 · Packaging and release | Each produces a dependency-bundled installer for their OS. Both run performance and failure tests and review dependencies. | Fresh-profile install/uninstall evidence, benchmarks, signed-off requirement matrix and documented limitations. |

## Test plan and definition of done

**Test execution.** The concrete test strategy, layout and CI setup are in `TestPlan.md`. Unit tests cover duration math, focus ordering, validation, path containment, request deduplication and metadata joins. Integration tests use timestamped video, A/B tones and a fake capture worker. Native tests use real windows, a second unrelated app, two displays where available and an actual audio input. Run the FR/UR checks on both supported platforms. A mock pass alone cannot close a native requirement.

| Failure exercise | Evidence required |
|---|---|
| Warm-up, overlap, keyframes | Save at startup, mid-segment and exactly at a target switch. Compare first/last visible frame markers and app tags. Replay both overlapping clips after eviction. |
| Disk full or removed | Capture on a limited test volume. Force failure before publication, then after rename before index commit. Restart twice. Recover once or clean up; verify completed files and index. |
| Worker crash or stale instance | Terminate worker during a save. UI shows recovery, releases pins, reopens completed clips and starts a new worker on request. |
| Privacy and audio | Deny permission, lock/unlock, disconnect mic and switch to an unlisted app with a visible secret marker. Inspect recordings for the marker and unintended tones. |
| Export and portability | Verify streams, timestamps and duration with ffprobe; decode through end with FFmpeg. Confirm original checksums. Install under ordinary user accounts. Verify bundled dependencies and, if FFmpeg is downloaded, test success and a recoverable offline failure. |

**Evidence record.** For each case enter requirement ID, commit, OS/build, hardware, encoder and preset, procedure, expected result, observed result, artifact path, tester and status. Start all rows as *unrun*. Mark a blocked Linux or Windows case separately so success on one OS cannot hide it.

**Working agreement.** Use one issue per requirement or defect, short feature branches and a reviewed pull request to main. Run formatting/linting and pytest on Windows and Linux for each pull request. Gate native capture with recorded hardware runs on both OSes. Pin dependency versions. Include reproduction steps with failures. A feature is done when the mapped checks pass, both owners review affected platform behavior and the README, plan and diagrams match the implementation.

## Traceability to the planning notes

The November requirements PDF already contains unique UR-01–06. Its NFR-02 is the file boundary and NFR-04 is single-instance behavior. Preserve these IDs when referring to earlier work. The table below resolves all additions from App Define; the acceptance criteria above are the verification targets.

| Original | Destination | Outcome |
|---|---|---|
| ADD-01 | UR-02, UR-03, FR-06 | Discover, browse and manage targets. |
| ADD-02, ADD-03 | UR-04, FR-07 | Global shortcut and safe rebinding. |
| ADD-04, ADD-05 | NFR-06, NFR-07 | Standalone capture and preferred libobs worker; platform proofs gate release. |
| ADD-06 | NFR-06 | Bundle Python dependencies. Allow FFmpeg download if needed. |
| ADD-07 | UR-06, FR-09 | App isolation and optional independent tracks. |
| ADD-08 | UR-05, FR-08 | Manual pause and monitoring pause have separate controls. |
| ADD-09 | FR-03, FR-12 | Browsable history in the first release. One-hour default, two-hour maximum; independent 30-second clip default. |
| ADD-10 | UR-01–06; canonical UI layout | PySide6 screens and tray invoke shared services. |
| ADD-11 | NFR-06 | Windows and Linux/X11 for the demo. |
| ADD-12 | FR-04, FR-11 | Trim, choose audio and remux/export. |
| ADD-13 | FR-10 | App and date filters. |
| ADD-14 | FR-12, NFR-01, NFR-08 | Duration, quality, RAM and frame-rate controls. |
| ADD-15 | FR-04, FR-11 | Import and export new media with original preservation. |
| ADD-16 | FR-13, NFR-02 | Low space, codec and storage recovery checks. |
| ADD-17 | NFR-01, NFR-05, NFR-08 | Measured resource use, latency, loss and quality. |
| ADD-18 | NFR-07; source layout | Separate capture, assembly, export and metadata owners. |

**Open product question.** Should the tray offer Quit to stop capture and exit MasterCut? Windows startup opt-in is already settled. Hardware and installer evidence remain outstanding.
