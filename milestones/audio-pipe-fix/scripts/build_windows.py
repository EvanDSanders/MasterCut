"""Build and smoke-test the Windows console edition. Run from any directory."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]


def run(args, **options):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True, **options)


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this script on Windows to build the Windows executable.")
    tools = {}
    for name in ("ffmpeg", "ffprobe"):
        location = shutil.which(name + ".exe")
        if not location:
            raise SystemExit(f"Install a static FFmpeg build and put {name}.exe on PATH.")
        tools[name] = Path(location).resolve()
    python = ROOT / ".venv-build" / "Scripts" / "python.exe"
    if not python.exists():
        venv.create(python.parents[1], with_pip=True)
    run([python, "-m", "pip", "install", "-r", ROOT / "requirements-monitor.txt",
         "-r", ROOT / "requirements-game-audio.txt", "PyInstaller>=6.11,<7"])
    run([python, "-m", "unittest", "Tests.test_windows_detection", "Tests.test_recorder",
         "Tests.test_replay", "Tests.test_game_audio", "Tests.test_audio_jitter", "Tests.test_audio_pipe", "-v"])

    # Build in a fresh directory; previous working builds remain usable.
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix="windows-", dir=dist))
    with tempfile.TemporaryDirectory(prefix="mastercut-build-") as temp:
        temp = Path(temp)
        run([python, "-m", "PyInstaller", "--onedir", "--console", "--name", "MasterCut",
             "--paths", ROOT, "--distpath", destination, "--workpath", temp / "work",
             "--specpath", temp, ROOT / "src" / "MasterCut.py"])
        app = destination / "MasterCut"
        media = app / "media"
        media.mkdir()
        for name, source in tools.items():
            shutil.copy2(source, media / (name + ".exe"))
        # A static build must also work without tools or DLLs on the developer's PATH.
        clean_env = os.environ.copy()
        windows = Path(os.environ["SYSTEMROOT"])
        clean_env["PATH"] = os.pathsep.join(map(str, (windows / "System32", windows)))
        for name in tools:
            run([media / (name + ".exe"), "-version"], env=clean_env,
                stdout=subprocess.DEVNULL)
        demo = temp / "demo"
        run([app / "MasterCut.exe", "--demo", demo], env=clean_env)
        clips = list((demo / "clips").glob("*.mkv"))
        if len(clips) != 1:
            raise RuntimeError("Packaged demo did not produce exactly one replay.")
        run([media / "ffmpeg.exe", "-v", "error", "-xerror", "-i", clips[0], "-f", "null", "-"],
            env=clean_env)
    print(f"Build passed. Keep the entire folder together:\n{app}")
    print(f'PowerShell:\n& "{app / "MasterCut.exe"}" --match glob --target "notepad.exe" --replay recordings')


if __name__ == "__main__":
    main()
