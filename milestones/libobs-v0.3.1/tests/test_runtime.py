import ctypes
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
from mastercut.runtime import prepare_worker
from mastercut.libobs import LibObs

class RuntimeTests(unittest.TestCase):
    def test_worker_location_and_upgrade(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); base = root / 'python'; base.mkdir()
            (base / 'python.exe').write_bytes(b'interpreter')
            dll = f'python{sys.version_info.major}{sys.version_info.minor}.dll'
            (base / dll).write_bytes(b'dll')
            runtime = root / 'obs'; binary = runtime / 'bin/64bit'; binary.mkdir(parents=True)
            for n in ['obs.dll','obs-ffmpeg-mux.exe','obs-nvenc-test.exe','obs-qsv-test.exe']:
                (binary / n).touch()
            host, env = prepare_worker(runtime, base, [str(root / 'packages')])
            self.assertEqual(Path(host).parent, binary)
            self.assertEqual(Path(host).read_bytes(), b'interpreter')
            self.assertEqual((binary / dll).read_bytes(), b'dll')
            self.assertEqual(env['PYTHONHOME'], str(base))
            self.assertEqual(env['PYTHONPATH'], str(root / 'packages'))
            (base / 'python.exe').write_bytes(b'updated')
            prepare_worker(runtime, base, [])
            self.assertEqual(Path(host).read_bytes(), b'updated')

    def test_incomplete_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError, 'runtime is incomplete'):
                prepare_worker(folder, folder, [])

    def test_module_error_diagnostics(self):
        engine = object.__new__(LibObs); engine.dll = Mock()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); plugin = root / 'obs-plugins/64bit/obs-ffmpeg.dll'
            self.assertIn('DLL missing', engine.load_module(root, 'obs-ffmpeg'))
            engine.dll.obs_open_module.assert_not_called()
            plugin.parent.mkdir(parents=True); plugin.touch()
            engine.dll.obs_open_module.return_value = -1
            self.assertIn('returned -1', engine.load_module(root, 'obs-ffmpeg'))
            engine.dll.obs_init_module.assert_not_called()
            def opened(pointer, *_):
                ctypes.cast(pointer, ctypes.POINTER(ctypes.c_void_p))[0] = 1
                return 0
            engine.dll.obs_open_module.side_effect = opened
            engine.dll.obs_init_module.return_value = False
            self.assertIn('initialization failed', engine.load_module(root, 'obs-ffmpeg'))
            engine.dll.obs_init_module.return_value = True
            self.assertIsNone(engine.load_module(root, 'obs-ffmpeg'))
