"""First-run configuration for MasterCut's own portable OBS installation."""
from dataclasses import replace
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time

from .capture import ObsCapture
from .settings import Settings
from .storage import Storage


def write_new(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('x', encoding='utf-8') as file:
            file.write(text)
    except FileExistsError:
        pass


def available_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def prepare(runtime, obs_exe, ffmpeg, ffprobe, data_root=None):
    runtime = Path(runtime).resolve()
    obs_exe = Path(obs_exe).resolve()
    expected = runtime / 'obs' / 'bin' / '64bit' / 'obs64.exe'
    if obs_exe != expected:
        raise ValueError('Automatic configuration is limited to the dedicated MasterCut OBS copy')
    runtime.mkdir(parents=True, exist_ok=True)
    config = runtime / 'mastercut.json'
    if config.exists():
        settings = Settings.load(config)
        settings = replace(settings, ffmpeg=ffmpeg, ffprobe=ffprobe)
    else:
        settings = Settings(root=str(Path(data_root or Path.home() / 'Videos' / 'MasterCut').resolve()),
                            obs_port=available_port(), ffmpeg=ffmpeg, ffprobe=ffprobe)
    settings.save(config)
    storage = Storage(settings.root, settings.min_free_mb)
    obs_config = runtime / 'obs' / 'config' / 'obs-studio'
    secret_file = obs_config / 'plugin_config' / 'obs-websocket' / 'config.json'
    write_new(secret_file, json.dumps({
        'first_load': False, 'server_enabled': True, 'server_port': settings.obs_port,
        'auth_required': True, 'server_password': secrets.token_urlsafe(32), 'alerts_enabled': False
    }, indent=2))
    connection = json.loads(secret_file.read_text(encoding='utf-8'))
    if not connection.get('auth_required') or not connection.get('server_password'):
        raise ValueError('Enable password authentication in the dedicated OBS WebSocket settings')
    if connection.get('server_port') != settings.obs_port:
        raise ValueError('OBS port differs from mastercut.json; restore matching values')
    write_new(obs_config / 'global.ini', '[General]\nFirstRun=false\n\n[Basic]\nProfile=MasterCut\nProfileDir=MasterCut\n\n[BasicWindow]\nPreviewEnabled=true\n')
    profile = f'''[General]
Name=MasterCut

[Output]
Mode=Simple

[SimpleOutput]
FilePath={storage.recordings.as_posix()}
RecFormat2=mkv
RecFormat=mkv
RecQuality=Small
RecEncoder=x264
RecRB=true
RecRBTime={settings.clip_seconds}
RecRBSize=256
RecRBPrefix=Replay
FileNameWithoutSpace=true

[Video]
BaseCX=1280
BaseCY=720
OutputCX=1280
OutputCY=720
FPSType=0
FPSCommon=30
AutoRemux=false

[Audio]
SampleRate=48000
ChannelSetup=Stereo
'''
    write_new(obs_config / 'basic' / 'profiles' / 'MasterCut' / 'basic.ini', profile)
    return settings, storage, connection['server_password']


def connect_or_launch(settings, storage, password, obs_exe, timeout=60):
    import obsws_python
    def connect():
        client = obsws_python.ReqClient(host='127.0.0.1', port=settings.obs_port,
                                       password=password, timeout=10)
        return ObsCapture(settings, storage, client)
    try:
        return connect()
    except Exception:
        # Never start another copy if this dedicated executable is already running.
        import psutil
        for process in psutil.process_iter(['exe']):
            try:
                if process.info['exe'] and Path(process.info['exe']).resolve() == Path(obs_exe).resolve():
                    raise RuntimeError('MasterCut OBS is running but unavailable. Close that OBS window and retry.')
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                continue
    process = subprocess.Popen([str(obs_exe), '--portable', '--multi', '--profile', 'MasterCut',
                                '--websocket_ipv4_only', '--disable-updater'], cwd=str(Path(obs_exe).parent))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('OBS exited during startup. Open the dedicated OBS executable to inspect the error.')
        try:
            return connect()
        except Exception:
            time.sleep(0.5)
    raise TimeoutError('OBS did not become ready. Dismiss any first-run dialog in OBS and retry Connect.')


def configure_desktop(engine):
    """Create missing desktop sources, preserving subsequent user scene edits."""
    if any(engine.status().values()):
        engine.validate()
        return
    s = engine.settings
    if engine.call('GetProfileList')['currentProfileName'] != s.profile:
        engine.call('SetCurrentProfile', profileName=s.profile)
    collections = engine.call('GetSceneCollectionList')
    if s.scene_collection not in collections['sceneCollections']:
        engine.call('CreateSceneCollection', sceneCollectionName=s.scene_collection)
    elif collections['currentSceneCollectionName'] != s.scene_collection:
        engine.call('SetCurrentSceneCollection', sceneCollectionName=s.scene_collection)
    scenes = {item['sceneName'] for item in engine.call('GetSceneList')['scenes']}
    if s.desktop_scene not in scenes:
        engine.call('CreateScene', sceneName=s.desktop_scene)
    inputs = {item['inputName'] for item in engine.call('GetInputList')['inputs']}
    kinds = set(engine.call('GetInputKindList', unversioned=True)['inputKinds'])
    if 'MasterCut Display' not in inputs:
        if 'monitor_capture' not in kinds:
            raise RuntimeError('OBS Windows Display Capture is unavailable')
        item = engine.call('CreateInput', sceneName=s.desktop_scene, inputName='MasterCut Display',
                           inputKind='monitor_capture', inputSettings={'monitor': 0, 'capture_cursor': True},
                           sceneItemEnabled=True)
        engine.call('SetSceneItemTransform', sceneName=s.desktop_scene, sceneItemId=item['sceneItemId'],
                    sceneItemTransform={'boundsType': 'OBS_BOUNDS_SCALE_INNER', 'boundsWidth': 1280.0,
                                        'boundsHeight': 720.0, 'positionX': 0.0, 'positionY': 0.0})
    if 'MasterCut System Audio' not in inputs:
        if 'wasapi_output_capture' not in kinds:
            raise RuntimeError('OBS Windows system-audio capture is unavailable')
        engine.call('CreateInput', sceneName=s.desktop_scene, inputName='MasterCut System Audio',
                    inputKind='wasapi_output_capture', inputSettings={'device_id': 'default'}, sceneItemEnabled=True)
    # Disable global audio inputs so this scene has exactly its explicit system audio.
    # Do this only on the first completed setup; later audio edits belong to the user.
    marker = Path(s.root) / 'desktop-setup.complete'
    if not marker.exists():
        special = engine.call('GetSpecialInputs')
        for input_name in special.values():
            if input_name:
                engine.call('SetInputMute', inputName=input_name, inputMuted=True)
        marker.write_text('1', encoding='utf-8')
    engine.call('SetCurrentProgramScene', sceneName=s.desktop_scene)
    engine.validate()
