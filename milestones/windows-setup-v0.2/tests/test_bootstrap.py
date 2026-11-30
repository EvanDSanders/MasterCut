from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from mastercut.bootstrap import prepare, configure_desktop
from mastercut.capture import ObsCapture
from test_backend import FakeObs


class SetupObs(FakeObs):
    def __init__(self, storage):
        super().__init__(storage)
        self.collections = []
        self.scenes = []
        self.inputs = []
        self.creation_count = 0

    def send(self, name, data=None, raw=False):
        if name == 'GetSceneCollectionList':
            return {'sceneCollections': self.collections, 'currentSceneCollectionName': 'MasterCut'}
        if name == 'CreateSceneCollection':
            self.collections.append(data['sceneCollectionName'])
            return {}
        if name == 'GetSceneList':
            return {'scenes': [{'sceneName': x} for x in self.scenes]}
        if name == 'CreateScene':
            self.scenes.append(data['sceneName'])
            return {}
        if name == 'GetInputList':
            return {'inputs': [{'inputName': x} for x in self.inputs]}
        if name == 'GetInputKindList':
            return {'inputKinds': ['monitor_capture', 'wasapi_output_capture']}
        if name == 'CreateInput':
            self.inputs.append(data['inputName'])
            self.creation_count += 1
            return {'sceneItemId': self.creation_count}
        if name == 'GetSpecialInputs':
            return {'desktop1': 'Desktop Audio', 'mic1': 'Mic/Aux'}
        return super().send(name, data, raw)


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.obs = self.root / 'obs/bin/64bit/obs64.exe'
        self.data = self.root / 'data'

    def prepare(self):
        return prepare(self.root, self.obs, 'ffmpeg', 'ffprobe', data_root=self.data)

    def test_first_run_creates_profile_and_secret(self):
        settings, storage, password = self.prepare()
        self.assertEqual(settings.clip_seconds, 180)
        self.assertGreater(len(password), 30)
        profile = self.root / 'obs/config/obs-studio/basic/profiles/MasterCut/basic.ini'
        self.assertIn('RecFormat2=mkv', profile.read_text())
        self.assertIn('RecRBTime=180', profile.read_text())
        self.assertTrue(storage.recordings.is_dir())
        self.assertNotIn(password, (self.root / 'mastercut.json').read_text())

    def test_repeat_run_preserves_password_and_profile_edits(self):
        settings, _, password = self.prepare()
        profile = self.root / 'obs/config/obs-studio/basic/profiles/MasterCut/basic.ini'
        profile.write_text('user edited profile', encoding='utf-8')
        again, _, secret = self.prepare()
        self.assertEqual(secret, password)
        self.assertEqual(again.obs_port, settings.obs_port)
        self.assertEqual(profile.read_text(), 'user edited profile')

    def test_refuses_personal_obs_path(self):
        with self.assertRaises(ValueError):
            prepare(self.root, self.root / 'personal/obs64.exe', 'ffmpeg', 'ffprobe', self.data)
        self.assertFalse((self.root / 'mastercut.json').exists())

    def test_refuses_disabled_authentication(self):
        self.prepare()
        file = self.root / 'obs/config/obs-studio/plugin_config/obs-websocket/config.json'
        value = json.loads(file.read_text())
        value['auth_required'] = False
        file.write_text(json.dumps(value))
        with self.assertRaises(ValueError): self.prepare()

    def test_desktop_setup_is_repeatable(self):
        settings, storage, _ = self.prepare()
        client = SetupObs(storage)
        engine = ObsCapture(settings, storage, client)
        configure_desktop(engine)
        self.assertEqual(client.creation_count, 2)
        self.assertEqual(client.collections, ['MasterCut'])
        first_mutes = client.calls.count('SetInputMute')
        self.assertEqual(first_mutes, 2)
        configure_desktop(engine)
        self.assertEqual(client.creation_count, 2)
        self.assertEqual(client.calls.count('SetInputMute'), first_mutes)
        self.assertEqual(client.scenes, ['MasterCut Desktop'])

    def test_active_output_not_reconfigured(self):
        settings, storage, _ = self.prepare()
        client = SetupObs(storage)
        engine = ObsCapture(settings, storage, client)
        configure_desktop(engine)
        client.buffer = True
        count = len(client.calls)
        configure_desktop(engine)
        self.assertNotIn('SetCurrentProgramScene', client.calls[count:])
