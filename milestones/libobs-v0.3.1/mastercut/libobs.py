"""ctypes bindings for the pinned OBS 32.0.2 x64 ABI, isolated in native_host.

This module never launches OBS Studio. Native Windows acceptance testing is
required before treating this adapter as a working recording release.
"""
import ctypes as C
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import threading
import time
import uuid

P, S, I, U, B, Z = C.c_void_p, C.c_char_p, C.c_int, C.c_uint32, C.c_bool, C.c_size_t


class VideoInfo(C.Structure):
    _fields_ = [('graphics_module', S), ('fps_num', U), ('fps_den', U),
                ('base_width', U), ('base_height', U), ('output_width', U),
                ('output_height', U), ('output_format', I), ('adapter', U),
                ('gpu_conversion', B), ('colorspace', I), ('range', I), ('scale_type', I)]


class AudioInfo(C.Structure):
    _fields_ = [('samples_per_sec', U), ('speakers', I)]


class Vec2(C.Structure):
    _fields_ = [('x', C.c_float), ('y', C.c_float)]


class CallData(C.Structure):
    _fields_ = [('stack', P), ('size', Z), ('capacity', Z), ('fixed', B)]


SIGNAL = C.CFUNCTYPE(None, P, P)


class LibObs:
    def __init__(self, config, storage):
        if sys.platform != 'win32' or C.sizeof(P) != 8:
            raise RuntimeError('Native recording currently requires 64-bit Windows')
        self.config, self.storage = config, storage
        self.sources, self.encoders, self.outputs = [], [], {}
        self.scene = None
        self.initialized = False
        self.callbacks = []
        self.saved = threading.Event()
        self.stopped = threading.Event()
        self.stop_code = 0
        self.started_at = None
        self.record_path = None
        root = Path(config.runtime).resolve()
        binary, plugins = root / 'bin/64bit', root / 'obs-plugins/64bit'
        # libobs uses LoadLibraryW internally, so AddDllDirectory alone is
        # insufficient. Configure its default search policy in this worker only.
        kernel = C.WinDLL('kernel32', use_last_error=True)
        kernel.SetDefaultDllDirectories.argtypes = [U]
        kernel.SetDefaultDllDirectories.restype = B
        if not kernel.SetDefaultDllDirectories(0x1000):  # DEFAULT_DIRS includes USER_DIRS
            raise C.WinError(C.get_last_error())
        self.dll_dirs = [os.add_dll_directory(str(binary)), os.add_dll_directory(str(plugins))]
        # The muxer resolves its companion executable relative to OBS's data paths.
        os.chdir(binary)
        self.dll = C.CDLL(str(binary / 'obs.dll'))
        self.bind()
        version = self.dll.obs_get_version_string().decode()
        if version != '32.0.2':
            raise RuntimeError(f'Expected libobs 32.0.2, found {version}; do not mix runtime versions')
        # obs_startup owns STA COM initialization and obs_shutdown balances it.
        try:
            self.dll.obs_add_data_path(str(root / 'data/libobs').encode())
            module_config = storage.inside(storage.root / 'native-config')
            module_config.mkdir(exist_ok=True)
            if not self.dll.obs_startup(b'en-US', str(module_config).encode(), None):
                raise RuntimeError('libobs initialization failed')
            self.initialized = True
            info = VideoInfo(b'libobs-d3d11', config.fps, 1, config.width, config.height,
                             config.width, config.height, 2, 0, True, 2, 1, 2)
            result = self.dll.obs_reset_video(C.byref(info))
            if result != 0:
                raise RuntimeError(f'Direct3D video initialization failed: {result}')
            if not self.dll.obs_reset_audio(C.byref(AudioInfo(48000, 2))):
                raise RuntimeError('Audio initialization failed')
            failures = []
            for name in ('obs-x264', 'obs-ffmpeg', 'win-wasapi', 'win-capture', 'obs-nvenc', 'obs-qsv11'):
                error = self.load_module(root, name)
                if error and name in ('obs-x264', 'obs-ffmpeg', 'win-wasapi', 'win-capture'):
                    failures.append(error)
            if failures:
                raise RuntimeError('Required capture plugins failed: ' + '; '.join(failures) +
                                   '. Full details: capture.log')
            self.dll.obs_post_load_modules()
            caps = self.capabilities()
            if 'replay_buffer' not in caps['outputs'] or 'ffmpeg_muxer' not in caps['outputs']:
                raise RuntimeError('FFmpeg recording/replay modules failed to load; see capture.log')
            if config.encoder not in caps['encoders']:
                raise RuntimeError(f'Encoder {config.encoder} is unavailable')
        except Exception:
            self.close()
            raise

    def load_module(self, root, name):
        path = root / 'obs-plugins/64bit' / (name + '.dll')
        error = None
        if not path.is_file():
            error = f'{name}: DLL missing at {path}'
        else:
            module = P()
            code = self.dll.obs_open_module(C.byref(module), str(path).encode(),
                                            str(root / 'data/obs-plugins' / name).encode())
            if code != 0 or not module:
                error = f'{name}: obs_open_module returned {code}'
            elif not self.dll.obs_init_module(module):
                error = f'{name}: initialization failed (may be unsupported hardware)'
        print(error or f'MasterCut: loaded {name}', file=sys.stderr, flush=True)
        return error

    def bind(self):
        definitions = {
            'obs_get_version_string': (S, []), 'obs_add_data_path': (None, [S]),
            'obs_startup': (B, [S,S,P]), 'obs_shutdown': (None, []),
            'obs_reset_video': (I, [C.POINTER(VideoInfo)]), 'obs_reset_audio': (B, [C.POINTER(AudioInfo)]),
            'obs_open_module': (I, [C.POINTER(P), S,S]), 'obs_init_module': (B, [P]),
            'obs_post_load_modules': (None, []), 'obs_get_video': (P, []), 'obs_get_audio': (P, []),
            'obs_data_create_from_json': (P, [S]), 'obs_data_release': (None, [P]),
            'obs_enum_input_types': (B, [Z,C.POINTER(S)]), 'obs_enum_encoder_types': (B, [Z,C.POINTER(S)]),
            'obs_enum_output_types': (B, [Z,C.POINTER(S)]),
            'obs_get_source_properties': (P, [S]), 'obs_properties_get': (P, [P,S]),
            'obs_properties_destroy': (None,[P]), 'obs_property_enabled': (B,[P]),
            'obs_property_list_item_count': (Z,[P]),
            'obs_property_list_item_name': (S,[P,Z]), 'obs_property_list_item_string': (S,[P,Z]),
            'obs_property_list_item_int': (C.c_longlong,[P,Z]),
            'obs_source_create': (P,[S,S,P,P]), 'obs_source_release': (None,[P]),
            'obs_source_get_width': (U,[P]), 'obs_source_get_height': (U,[P]),
            'obs_source_set_audio_mixers': (None,[P,U]),
            'obs_scene_create': (P,[S]), 'obs_scene_get_source': (P,[P]),
            'obs_scene_add': (P,[P,P]), 'obs_scene_release': (None,[P]),
            'obs_sceneitem_set_bounds_type': (None,[P,I]), 'obs_sceneitem_set_bounds': (None,[P,C.POINTER(Vec2)]),
            'obs_set_output_source': (None,[U,P]),
            'obs_video_encoder_create': (P,[S,S,P,P]), 'obs_audio_encoder_create': (P,[S,S,P,Z,P]),
            'obs_encoder_set_video': (None,[P,P]), 'obs_encoder_set_audio': (None,[P,P]),
            'obs_encoder_release': (None,[P]), 'obs_output_create': (P,[S,S,P,P]),
            'obs_output_set_video_encoder': (None,[P,P]), 'obs_output_set_audio_encoder': (None,[P,P,Z]),
            'obs_output_start': (B,[P]), 'obs_output_stop': (None,[P]), 'obs_output_active': (B,[P]),
            'obs_output_pause': (B,[P,B]), 'obs_output_paused': (B,[P]),
            'obs_output_release': (None,[P]), 'obs_output_get_last_error': (S,[P]),
            'obs_output_get_signal_handler': (P,[P]), 'obs_output_get_proc_handler': (P,[P]),
            'signal_handler_connect': (None,[P,S,SIGNAL,P]),
            'proc_handler_call': (B,[P,S,C.POINTER(CallData)]),
            'calldata_get_string': (B,[P,S,C.POINTER(S)]),
            'calldata_get_data': (B,[P,S,P,Z]), 'bfree': (None,[P]),
        }
        for name, (result, args) in definitions.items():
            function = getattr(self.dll, name)
            function.restype, function.argtypes = result, args

    @contextmanager
    def data(self, value):
        pointer = self.dll.obs_data_create_from_json(json.dumps(value).encode())
        if not pointer:
            raise RuntimeError('Cannot allocate native settings')
        try:
            yield pointer
        finally:
            self.dll.obs_data_release(pointer)

    def enum(self, function):
        result, index, value = [], 0, S()
        while function(index, C.byref(value)):
            result.append(value.value.decode())
            index += 1
        return result

    def capabilities(self):
        return {'inputs': self.enum(self.dll.obs_enum_input_types),
                'encoders': self.enum(self.dll.obs_enum_encoder_types),
                'outputs': self.enum(self.dll.obs_enum_output_types)}

    def windows(self, kind='window_capture'):
        properties = self.dll.obs_get_source_properties(kind.encode())
        if not properties:
            return []
        try:
            prop = self.dll.obs_properties_get(properties, b'window')
            if not prop:
                return []
            result = []
            for i in range(self.dll.obs_property_list_item_count(prop)):
                name = self.dll.obs_property_list_item_name(prop, i)
                value = self.dll.obs_property_list_item_string(prop, i)
                if value:
                    result.append({'name': (name or b'').decode('utf-8', 'replace'),
                                   'value': value.decode('utf-8', 'replace')})
            return result
        finally:
            self.dll.obs_properties_destroy(properties)

    def source(self, kind, name, settings, mixer=1):
        with self.data(settings) as data:
            source = self.dll.obs_source_create(kind.encode(), name.encode(), data, None)
        if not source:
            raise RuntimeError(f'Cannot create {kind} capture source')
        self.sources.append(source)
        self.dll.obs_source_set_audio_mixers(source, mixer)
        item = self.dll.obs_scene_add(self.scene, source)
        if not item:
            raise RuntimeError('Cannot add capture source to scene')
        return source, item

    def prepare_capture(self, target):
        self.storage.check_space()
        if self.outputs:
            raise RuntimeError('Stop the current session before changing targets')
        self.scene = self.dll.obs_scene_create(b'MasterCut')
        if not self.scene:
            raise RuntimeError('Cannot allocate capture scene')
        self.dll.obs_set_output_source(0, self.dll.obs_scene_get_source(self.scene))
        desktop = target.get('kind') == 'monitor_capture'
        kind = target['kind']
        if kind not in ('monitor_capture','window_capture','game_capture'):
            raise ValueError('Unsupported source kind')
        if desktop:
            settings = {'monitor': int(target.get('monitor',0)), 'capture_cursor': True}
        else:
            if not target.get('window'):
                raise ValueError('A matching capture window is required')
            if self.config.application_audio:
                properties = self.dll.obs_get_source_properties(kind.encode())
                try:
                    audio_option = self.dll.obs_properties_get(properties, b'capture_audio') if properties else None
                    if not audio_option or not self.dll.obs_property_enabled(audio_option):
                        raise RuntimeError('Application-only audio is unavailable on this capture path. Select all-system audio explicitly or use a supported Windows version.')
                finally:
                    if properties:
                        self.dll.obs_properties_destroy(properties)
            settings = {'window': target['window'], 'priority': 2, 'capture_cursor': True,
                        'capture_audio': self.config.application_audio, 'capture_mode': 'window', 'method': 0}
        video, item = self.source(kind, 'MasterCut Video', settings)
        self.dll.obs_sceneitem_set_bounds_type(item, 2)
        self.dll.obs_sceneitem_set_bounds(item, C.byref(Vec2(self.config.width, self.config.height)))
        if desktop or not self.config.application_audio:
            self.source('wasapi_output_capture', 'System audio', {'device_id':'default'})
        if self.config.microphone:
            self.source('wasapi_input_capture', 'Microphone', {'device_id':'default'}, 2)
        deadline = time.monotonic() + 12
        while self.dll.obs_source_get_width(video) == 0 and time.monotonic() < deadline:
            time.sleep(.1)
        if self.dll.obs_source_get_width(video) == 0:
            raise RuntimeError('The selected window produced no capture surface. Try another capture method; desktop fallback is disabled.')
        encoder_settings = {'rate_control':'CBR','bitrate':self.config.bitrate_kbps,'keyint_sec':2}
        if self.config.encoder == 'obs_x264':
            encoder_settings['preset'] = 'veryfast'
        with self.data(encoder_settings) as data:
            encoder = self.dll.obs_video_encoder_create(self.config.encoder.encode(), b'MasterCut video', data, None)
        if not encoder:
            raise RuntimeError('Video encoder initialization failed')
        self.encoders.append(encoder)
        self.dll.obs_encoder_set_video(encoder, self.dll.obs_get_video())
        for mixer in range(2 if self.config.microphone else 1):
            with self.data({'bitrate':160}) as data:
                encoder = self.dll.obs_audio_encoder_create(b'ffmpeg_aac', f'MasterCut audio {mixer}'.encode(), data, mixer, None)
            if not encoder:
                raise RuntimeError('AAC encoder initialization failed')
            self.encoders.append(encoder)
            self.dll.obs_encoder_set_audio(encoder, self.dll.obs_get_audio())

    def start(self, target, recording=False):
        try:
            self.prepare_capture(target)
            name = 'recording' if recording else 'buffer'
            self.record_path = self.storage.recordings / f'Recording-{uuid.uuid4().hex}.mkv' if recording else None
            settings = ({'path': str(self.record_path)} if recording else {
                'directory': str(self.storage.recordings), 'format':'Replay-%CCYY-%MM-%DD_%hh-%mm-%ss',
                'extension':'mkv','allow_spaces':False,'max_time_sec':self.config.clip_seconds,
                'max_size_mb':self.config.buffer_mb})
            with self.data(settings) as data:
                output = self.dll.obs_output_create(b'ffmpeg_muxer' if recording else b'replay_buffer', name.encode(), data, None)
            if not output:
                raise RuntimeError('Cannot create recording output')
            self.outputs[name] = output
            self.dll.obs_output_set_video_encoder(output, self.encoders[0])
            for index, encoder in enumerate(self.encoders[1:]):
                self.dll.obs_output_set_audio_encoder(output, encoder, index)
            @SIGNAL
            def saved(_, cd):
                self.saved.set()
            @SIGNAL
            def stopped(_, cd):
                code = C.c_longlong()
                self.dll.calldata_get_data(cd, b'code', C.byref(code), C.sizeof(code))
                self.stop_code = code.value
                self.stopped.set()
            self.callbacks = [saved, stopped]
            signal = self.dll.obs_output_get_signal_handler(output)
            self.dll.signal_handler_connect(signal, b'stop', stopped, None)
            if not recording:
                self.dll.signal_handler_connect(signal, b'saved', saved, None)
            self.stopped.clear()
            self.stop_code = 0
            if not self.dll.obs_output_start(output):
                error = self.dll.obs_output_get_last_error(output)
                raise RuntimeError((error or b'Capture output failed to start').decode('utf-8','replace'))
            self.started_at = time.monotonic()
            return self.status()
        except Exception:
            self.release_capture()
            raise

    def status(self):
        return {'buffer_active':bool(self.outputs.get('buffer') and self.dll.obs_output_active(self.outputs['buffer'])),
                'recording_active':bool(self.outputs.get('recording') and self.dll.obs_output_active(self.outputs['recording'])),
                'elapsed_seconds': round(time.monotonic()-self.started_at,1) if self.started_at else 0,
                'error_code':self.stop_code}

    def save(self):
        self.storage.check_space()
        output = self.outputs.get('buffer')
        if not output or not self.dll.obs_output_active(output):
            raise RuntimeError('No active replay buffer')
        if not self.started_at or time.monotonic()-self.started_at < 3:
            raise RuntimeError('The buffer is warming up. Wait at least three seconds.')
        self.saved.clear()
        data = CallData()
        handler = self.dll.obs_output_get_proc_handler(output)
        if not self.dll.proc_handler_call(handler, b'save', C.byref(data)):
            raise RuntimeError('Replay save procedure is unavailable')
        if not self.saved.wait(30):
            raise TimeoutError('Replay save was not confirmed. Inspect recordings before retrying.')
        data = CallData()
        try:
            if not self.dll.proc_handler_call(handler, b'get_last_replay', C.byref(data)):
                raise RuntimeError('Cannot retrieve saved replay path')
            path = S()
            if not self.dll.calldata_get_string(C.byref(data), b'path', C.byref(path)) or not path.value:
                raise RuntimeError('Replay saved without a path')
            return str(self.storage.inside(path.value.decode('utf-8')))
        finally:
            if data.stack:
                self.dll.bfree(data.stack)

    def stop(self):
        path = str(self.record_path) if self.record_path else None
        for output in self.outputs.values():
            if self.dll.obs_output_active(output):
                self.stopped.clear()
                self.dll.obs_output_stop(output)
                if not self.stopped.wait(15):
                    raise TimeoutError('Recording did not stop cleanly; restart the capture worker')
        code = self.stop_code
        self.release_capture()
        if code:
            raise RuntimeError(f'Capture ended with libobs error code {code}; inspect capture.log')
        return path

    def pause(self, paused):
        output = self.outputs.get('recording')
        if not output or not self.dll.obs_output_pause(output, paused):
            raise RuntimeError('This recording output does not support the requested pause')
        return paused

    def release_capture(self):
        for output in self.outputs.values():
            self.dll.obs_output_release(output)
        self.outputs.clear()
        self.callbacks.clear()
        if self.initialized:
            self.dll.obs_set_output_source(0, None)
        if self.scene:
            self.dll.obs_scene_release(self.scene)
            self.scene = None
        for source in self.sources:
            self.dll.obs_source_release(source)
        self.sources.clear()
        for encoder in self.encoders:
            self.dll.obs_encoder_release(encoder)
        self.encoders.clear()
        self.started_at = None
        self.record_path = None

    def close(self):
        if self.initialized:
            self.stop()
            self.dll.obs_shutdown()
            self.initialized = False
        for directory in getattr(self, 'dll_dirs', []):
            directory.close()
