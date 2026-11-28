"""Bundle the desktop recorder, smoke-test it, and optionally build a per-user installer."""
import argparse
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", action="store_true", help="also run the Inno Setup 6 compiler (ISCC.exe)")
    args = parser.parse_args()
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
    run([python, "-m", "pip", "install", "-r", ROOT / "requirements.txt", "PyInstaller>=6.11,<7"])
    run([python, "-m", "src.MasterCut", "--doctor"])
    run([python, "-m", "unittest", "discover", "-s", "Tests", "-v"])

    # Build in a fresh directory; previous working builds remain usable.
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix="windows-", dir=dist))
    with tempfile.TemporaryDirectory(prefix="mastercut-build-") as temp:
        temp = Path(temp)
        run([python, "-m", "PyInstaller", "--onedir", "--console", "--hide-console", "hide-early",
             "--name", "MasterCut", "--add-data", f"{ROOT / 'MasterCut.svg'}:.",
             "--add-data", f"{ROOT / 'src/UI/Common/*.css.py'}:src/UI/Common",
             "--add-data", f"{ROOT / 'src/UI/Resources'}:src/UI/Resources",
             "--hidden-import", "winaudio", "--exclude-module", "pylibobs",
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
        clean_env.update(APPDATA=str(temp / "roaming"), LOCALAPPDATA=str(temp / "local"))
        for name in tools:
            run([media / (name + ".exe"), "-version"], env=clean_env,
                stdout=subprocess.DEVNULL)
        demo = temp / "demo"
        run([app / "MasterCut.exe", "--doctor"], env=clean_env)
        run([app / "MasterCut.exe", "--smoke-ui"], env=clean_env, timeout=45)
        run([app / "MasterCut.exe", "--demo", demo], env=clean_env)
        clips = list((demo / "clips").glob("*.mkv"))
        if len(clips) != 1:
            raise RuntimeError("Packaged demo did not produce exactly one replay.")
        run([media / "ffmpeg.exe", "-v", "error", "-xerror", "-i", clips[0], "-f", "null", "-"],
            env=clean_env)
    print(f"Build passed. Keep the entire folder together:\n{app}")
    if args.installer:
        compiler = shutil.which("ISCC.exe")
        if not compiler:
            raise SystemExit("The portable folder is ready. Add Inno Setup 6's ISCC.exe to PATH for setup.")
        run([compiler, f"/DBundleDir={app}", f"/O{destination}", ROOT / "scripts/MasterCut.iss"])
        print(f"Installer: {destination / 'MasterCut-Setup.exe'}")


if __name__ == "__main__":
    main()
