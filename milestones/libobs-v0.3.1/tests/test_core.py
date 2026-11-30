import ctypes
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from mastercut.config import Config, Application
from mastercut.controller import Controller, choose_target
from mastercut.hotkeys import parse_hotkey
from mastercut.libobs import VideoInfo, AudioInfo, CallData
from mastercut.media import MediaService
from mastercut.storage import Storage


class FakeClient:
    def __init__(self,storage):
        self.storage=storage;self.active=False;self.recording=False;self.starts=[];self.stops=0
        self.rows=[{'name':'Game','value':'Game title:WindowClass:game.exe'}]
        self.closed=False

    def call(self,command,**data):
        if command=='status':return {'buffer_active':self.active,'recording_active':self.recording,'error_code':0}
        if command=='windows':return self.rows
        if command=='start':
            self.starts.append(data);self.recording=data.get('recording',False);self.active=not self.recording
        if command=='stop':self.stops+=1;self.active=False;self.recording=False
        if command=='save':
            if not self.active:raise RuntimeError('No buffer')
            path=self.storage.recordings/f'clip-{len(self.storage.list())}.mkv';path.write_bytes(b'fake');return str(path)
    def close(self):self.closed=True


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config=Config(str(self.root),str(self.root/'runtime'),min_free_mb=0,
                           applications=[Application(str(self.root/'game.exe'),'Game')])
        self.storage=Storage(self.root,0);self.client=FakeClient(self.storage)
        self.control=Controller(self.config,self.storage,self.client)
        self.processes=[{'name':'game.exe','path':str(self.root/'game.exe'),'pid':123}]

    def test_settings_round_trip(self):
        path=self.root/'settings.json';self.config.save(path)
        self.assertEqual(Config.load(path),self.config)

    def test_duplicate_application_rejected(self):
        self.config.applications.append(self.config.applications[0])
        with self.assertRaises(ValueError):self.config.validate()

    def test_unsupported_settings_rejected(self):
        self.config.clip_seconds=0
        with self.assertRaises(ValueError):self.config.validate()

    def test_global_hotkey_parser(self):
        self.assertEqual(parse_hotkey('Ctrl+Alt+S'),(0x4003,ord('S')))
        self.assertEqual(parse_hotkey('Shift+F12'),(0x4004,0x7B))
        for text in ['S','Ctrl+','Ctrl+Ctrl+S','Ctrl+F25','Ctrl+Alt+Delete','Ctrl+S, Ctrl+X']:
            with self.assertRaises(ValueError,msg=text):parse_hotkey(text)

    def test_already_running_app_starts_without_manual_action(self):
        self.control.tick(self.processes)
        self.assertTrue(self.client.active)
        self.assertEqual(len(self.client.starts),1)
        self.control.tick(self.processes)
        self.assertEqual(len(self.client.starts),1)

    def test_new_app_starts_later(self):
        self.control.tick([]);self.assertFalse(self.client.active)
        self.control.tick(self.processes);self.assertTrue(self.client.active)

    def test_waits_for_window(self):
        self.client.rows=[];self.control.tick(self.processes)
        self.assertFalse(self.client.active)

    def test_nonselected_apps_do_not_start(self):
        self.control.tick([{'path':str(self.root/'other.exe'),'name':'other.exe'}])
        self.assertFalse(self.client.active)

    def test_disabled_app_does_not_start(self):
        self.config.applications[0].enabled=False;self.control.tick(self.processes)
        self.assertFalse(self.client.active)

    def test_application_exit_stops_buffer(self):
        self.control.tick(self.processes);self.control.tick([])
        self.assertFalse(self.client.active);self.assertEqual(self.client.stops,1)

    def test_disabling_active_application_stops(self):
        self.control.tick(self.processes);self.config.applications[0].enabled=False
        self.control.tick(self.processes);self.assertFalse(self.client.active)

    def test_manual_desktop_is_not_replaced(self):
        self.control.start_desktop();self.control.tick(self.processes)
        self.assertTrue(self.control.manual);self.assertEqual(len(self.client.starts),1)

    def test_monitoring_can_be_paused(self):
        self.control.enabled=False;self.control.tick(self.processes)
        self.assertFalse(self.client.active)

    def test_same_name_different_path_refused(self):
        others=self.processes+[{'path':str(self.root/'other/game.exe'),'name':'game.exe'}]
        with self.assertRaisesRegex(RuntimeError,'Ambiguous'):choose_target(self.config.applications[0],others,self.client.rows)

    def test_save_tags_application(self):
        self.control.tick(self.processes);row=self.control.save_clip()
        self.assertEqual(row['application'],'Game');self.assertTrue(self.client.active)

    def test_disk_low_stops_capture_and_monitoring(self):
        self.control.tick(self.processes)
        with patch.object(self.storage,'check_space',side_effect=OSError('disk full')):
            with self.assertRaisesRegex(RuntimeError,'disk space'):self.control.tick(self.processes)
        self.assertFalse(self.client.active);self.assertFalse(self.control.enabled)

    def test_paths_cannot_escape_data_root(self):
        with self.assertRaises(ValueError):self.storage.inside(self.root/'../outside.mkv')

    def test_storage_duplicate_registration(self):
        self.control.tick(self.processes);row=self.control.save_clip()
        self.assertEqual(self.storage.register(row['path'])['id'],row['id'])

    def test_ffi_structure_layout_for_x64(self):
        if ctypes.sizeof(ctypes.c_void_p)!=8:self.skipTest('x64 layout')
        self.assertEqual(ctypes.sizeof(VideoInfo),56)
        self.assertEqual(VideoInfo.colorspace.offset,44)
        self.assertEqual(ctypes.sizeof(AudioInfo),8)
        self.assertEqual(ctypes.sizeof(CallData),32)

    def test_close_releases_client(self):
        self.control.tick(self.processes);self.control.close()
        self.assertTrue(self.client.closed);self.assertFalse(self.client.active)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class MediaTests(unittest.TestCase):
    def test_real_media_export_trim_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            storage=Storage(directory,0);config=Config(directory,directory,min_free_mb=0)
            media=MediaService(config,storage);source=storage.recordings/'source.mkv'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=160x120:rate=30',
                            '-f','lavfi','-i','sine=frequency=440','-t','3','-c:v','libx264','-c:a','aac',str(source)],check=True)
            whole=media.export(source);self.assertTrue(Path(whole['path']).is_file())
            trim=media.export(source,.5,1.5,[]);info=media.probe(trim['path'])
            self.assertAlmostEqual(float(info['format']['duration']),1,delta=.12)
            self.assertFalse(any(s['codec_type']=='audio' for s in info['streams']))
            with self.assertRaises(ValueError):media.export(source,2,1)
            with self.assertRaises(ValueError):media.export(source,audio_tracks=[9])
            self.assertFalse(list(storage.exports.glob('*.partial.mp4')))
