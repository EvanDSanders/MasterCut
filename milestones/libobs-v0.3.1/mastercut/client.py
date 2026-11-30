import json
from pathlib import Path
import queue
import subprocess
import sys
import threading


class CaptureClient:
    def __init__(self, config_path, log_path):
        executable, environment = sys.executable, None
        if sys.platform == 'win32':
            from .config import Config
            from .runtime import prepare_worker
            executable, environment = prepare_worker(Config.load(config_path).runtime)
        self.lock = threading.RLock()
        self.responses = queue.Queue()
        self.sequence = 0
        log_path = Path(log_path)
        if log_path.exists() and log_path.stat().st_size > 5*1024*1024:
            log_path.replace(log_path.with_suffix('.log.1'))
        self.log = open(log_path, 'a', encoding='utf-8')
        self.process = subprocess.Popen(
            [executable, '-u', '-m', 'mastercut.native_host', '--config', str(Path(config_path).resolve())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            env=environment, text=True, encoding='utf-8', bufsize=1,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def read():
            try:
                for line in self.process.stdout:
                    self.responses.put(json.loads(line))
            except Exception as error:
                self.responses.put({'error':f'Capture protocol failed: {error}'})
            finally:
                self.responses.put({'error':'Capture worker stopped; inspect capture.log and reconnect'})
        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()
        try:
            ready = self.receive(60)
            if not ready.get('ready'):
                raise RuntimeError(ready.get('error','Capture initialization failed'))
            self.capabilities = ready['capabilities']
        except Exception:
            self.terminate()
            raise

    def receive(self, timeout):
        try:
            return self.responses.get(timeout=timeout)
        except queue.Empty:
            self.terminate()
            raise TimeoutError('Capture worker timed out and was stopped to avoid accepting stale replies')

    def call(self, command, **data):
        with self.lock:
            if self.process.poll() is not None:
                raise RuntimeError('Capture worker is not running; reconnect')
            self.sequence += 1
            self.process.stdin.write(json.dumps({'id':self.sequence,'command':command,'data':data})+'\n')
            self.process.stdin.flush()
            response = self.receive(45)
            if response.get('id') != self.sequence:
                self.terminate()
                raise RuntimeError(response.get('error','Unexpected capture response'))
            if 'error' in response:
                raise RuntimeError(response['error'])
            return response.get('result')

    def close(self):
        try:
            if self.process.poll() is None:
                self.call('shutdown')
                self.process.wait(timeout=10)
        finally:
            self.terminate()

    def terminate(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=10)
        if self.process.stdin:
            self.process.stdin.close()
        self.reader.join(timeout=2)
        if self.process.stdout:
            self.process.stdout.close()
        self.log.close()
