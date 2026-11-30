# Windows package update — 0.2

Added: double-click online dependency installer, separate portable OBS configuration,
automatic desktop/system-audio scene setup, and a basic Tk recording control panel.
The planned PySide6 editor and tray UI remain pending. The control panel now provides
buttons for buffering, clipping, recording, export and application watching.
Windows installer/capture acceptance testing remains pending; Python setup tests use
a simulated OBS client. The data root plus the dedicated runtime are configured
write locations. WinGet installations also write their standard installation paths.

The original backend traceability follows; its capture/performance limitations still apply.

# Requirement traceability — prototype 0.1

The supplied requirements include blank FR/NFR entries and repeated UR-00 IDs.
Those entries are not treated as defined requirements. This table distinguishes
implemented code from live acceptance testing and future work.

| Requirement/source | Implementation | Status |
|---|---|---|
| FR-01: detect and record selected applications | ApplicationMonitor.tick, process-name mapping, ObsCapture.start_buffer | Implemented via manually configured OBS scenes; Windows validation pending |
| FR-02: display recording | RecordingService.start_recording, desktop scene | Implemented through OBS; Windows validation pending |
| FR-03: buffer and clip trigger | start_buffer/save_clip, CLI and hotkey listener | Implemented using OBS replay memory; disk-backed history pending |
| FR-04: preview and select footage | MediaService.probe/export supports time selections | Backend trimming implemented; preview UI pending |
| NFR-01: max 4 GB RAM | OBS replay-memory configuration guidance | Not enforced; profiling required across Python, OBS, FFmpeg |
| NFR-02: only configured paths | Storage.inside, unique export paths, configured OBS recording path | MasterCut normal write paths constrained; OBS configuration/log writes require separate treatment |
| NFR-03: live recorded footage stored as MKV in configured path | OBS profile validation; manual recording/replay save output | MKV outputs implemented; replay history itself remains in memory, so requirement is only partially met |
| UR-01: desktop on demand | record-start/record-stop | Implemented; Windows validation pending |
| UR-02 / unnamed UR: application whitelist/configuration | Settings.applications and watcher | JSON configuration implemented; UI pending |
| Unnamed UR: clip hotkey/button | hotkeys command / RecordingService.save_clip | Hotkey code implemented; live test and GUI button pending |
| Unnamed UR: system tray controls | Service methods usable by Qt | Tray UI pending |
| Group plan: FFmpeg trimming/audio tracks | MediaService.export | Implemented; real synthetic-media integration test passed |
| Group plan: pause | No API yet | Pending |
| Group plan: 1–2 hour history | No retention manager yet | Pending scope confirmation and disk-backed capture design |
| UI: app/date library filtering | Storage.list application filter, created_at metadata | Application filter implemented; date filter and thumbnails pending |
| UI: capture FPS/quality controls | Manually configured in OBS | Backend/UI settings integration pending |
| Scope: disk warnings and errors | check_space, exceptions, partial-export cleanup | Basic behavior implemented; continuous manual-recording monitoring pending |
| Scope: low CPU and no clipping stutter | None measured on target hardware | Windows performance test pending |

## Windows acceptance checks

1. Run doctor successfully; confirm wrong OBS profile/path prevents capture.
2. Record desktop motion and sound; verify MKV output and clean stop.
3. Save two replay clips without stopping buffering; verify distinct playable files.
4. Start a configured game; verify its scene is selected and only its video/audio
   are captured. Test unrelated sound from a browser to check isolation.
5. Save with Ctrl+Alt+S while the game has focus; verify no duplicate pending jobs.
6. Exit the game; verify the watcher stops only the buffer it started.
7. Export/remux and trim a real clip; confirm audio synchronization and duration.
8. Test low disk reserve, OBS disconnect, and unavailable game/window sources.
9. Measure RAM, CPU, GPU and frame-time impact before/during a clip save.
10. Verify paths, metadata and recording correctness before declaring requirements
    complete. Do not submit the automated tests as evidence for Windows-only checks.
