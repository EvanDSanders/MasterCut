# MasterCut
A Windows and Linux video clipping app. It keeps a rolling buffer of the game you are playing and saves the moment that just happened as a clip.

Linux/X11 works today. The Windows backends are not written yet.

## What it does
- **Records the right window.** Add games on the Configure tab by window class, title, glob or regex. Every open match lights up yellow; the one you focused most recently is recorded and lights up red. Other windows never replace it.
- **Keeps a rolling MKV buffer** in `<video folder>/Buffer/`, deleting chunks older than the history length.
- **Takes clips** from the button, the tray or a global hotkey. After the clip delay, the last clip-duration of chunks is joined into `Clips/Apps/<game>/Clip<ID>.mkv`.
- **Records audio on fixed tracks:** Game Audio (the recorded app's own sound), then one track per audio rule. Devices that come and go never shift tracks. Matching devices light up orange.
- **Stores clip information** in the file (time, length, game, other detected games, audio device connections, ...).
- **Edits:** trim, per-track volume and mute, Save (replace) or Save New (`Clips/Exports/Clip_<name>_<ID>.<format>`). Tracks that never had a device are hidden; sections without a device are hatched red.
- **Records the desktop** (the display under the mouse) or a window or display you pick.

## Requirements
- Python 3.12, `ffmpeg` on the path, PipeWire or PulseAudio with `pactl` and `parec`, an X11 session.
- `pip install -r requirements.txt`

## Run
```
./run.sh            # or: python3 -m src.MasterCut
```
Tick **MasterCut Enabled** to start recording detected windows.

## Develop
```
src/UI/Compile.sh                 # after editing any Designer/*.ui
python3 -m Tests.test_buffer
python3 -m unittest Tests.test_shm -v  # native checks need an X11 session
```

### Capture performance and fallback

X11 window and display capture prefer MIT-SHM shared memory (system `libX11`
and `libXext`). If unavailable or rejected, capture automatically uses the
original X socket reads. Window capture still uses XComposite in either mode;
fallback never substitutes desktop capture for a window.

For diagnostics, force socket reads with `MASTERCUT_NO_SHM=1 ./run.sh`.
Shared segments are recreated on resize and released when capture ends.
Frames are scaled and converted to YUV420 before entering ffmpeg, reducing pipe
traffic. Actual capture rate depends on hardware; encoded FPS may include
duplicated frames and is not a measure of unique captured frames.
Settings are stored in `~/.config/MasterCut/settings.json`. See `structure.md` for the code layout and `MasterCut-Plan.md` for the plan.
