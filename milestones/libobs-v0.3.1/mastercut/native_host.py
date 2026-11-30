"""Private JSON-lines worker. Loads libobs directly, not OBS Studio."""
import argparse
import json
import os
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    # Keep native library log output out of the request/response stream.
    wire = os.fdopen(os.dup(sys.stdout.fileno()), 'w', encoding='utf-8', buffering=1)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    engine = None
    try:
        from .config import Config
        from .storage import Storage
        from .libobs import LibObs
        config = Config.load(args.config)
        engine = LibObs(config, Storage(config.root, config.min_free_mb))
        wire.write(json.dumps({'ready': True, 'capabilities': engine.capabilities()})+'\n')
        for line in sys.stdin:
            request = json.loads(line)
            request_id = request.get('id')
            try:
                command, data = request['command'], request.get('data', {})
                if command == 'status': result = engine.status()
                elif command == 'windows': result = engine.windows(data.get('kind','window_capture'))
                elif command == 'start': result = engine.start(data['target'], data.get('recording',False))
                elif command == 'save': result = engine.save()
                elif command == 'stop': result = engine.stop()
                elif command == 'pause': result = engine.pause(data['paused'])
                elif command == 'shutdown':
                    engine.close()
                    engine = None
                    result = None
                else: raise ValueError('Unknown capture command')
                wire.write(json.dumps({'id':request_id, 'result':result})+'\n')
                if command == 'shutdown': break
            except Exception as error:
                wire.write(json.dumps({'id':request_id, 'error':str(error)})+'\n')
    except Exception as error:
        wire.write(json.dumps({'ready':False,'error':str(error)})+'\n')
        return 1
    finally:
        if engine:
            engine.close()
        wire.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
