"""Place the private Python worker beside OBS's executable-relative helpers."""
import os
from pathlib import Path
import shutil
import sys


def prepare_worker(runtime, base_prefix=None, module_paths=None):
    base = Path(base_prefix or sys.base_prefix).resolve()
    binary = Path(runtime).resolve() / 'bin' / '64bit'
    # Use the real interpreter, not the venv redirector (which launches elsewhere).
    originals = [base / 'python.exe', base / f'python{sys.version_info.major}{sys.version_info.minor}.dll']
    if (base / 'python3.dll').exists():
        originals.append(base / 'python3.dll')
    required = ['obs.dll', 'obs-ffmpeg-mux.exe', 'obs-nvenc-test.exe', 'obs-qsv-test.exe']
    missing = [str(p) for p in originals if not p.is_file()]
    missing += [str(binary / n) for n in required if not (binary / n).is_file()]
    if missing:
        raise RuntimeError('Capture runtime is incomplete: ' + ', '.join(missing))
    host = binary / 'mastercut-python.exe'
    for source in originals:
        target = host if source.name == 'python.exe' else binary / source.name
        if not target.exists() or source.read_bytes() != target.read_bytes():
            shutil.copy2(source, target)
    env = os.environ.copy()
    env['PYTHONHOME'] = str(base)
    # Reuse this installation's package paths; keep OBS's native DLLs isolated
    # from Qt by loading them only in this worker process.
    env['PYTHONPATH'] = os.pathsep.join(str(Path(p).resolve()) for p in
                                      (sys.path if module_paths is None else module_paths) if p)
    env['PATH'] = str(binary) + os.pathsep + env.get('PATH', '')
    return str(host), env
