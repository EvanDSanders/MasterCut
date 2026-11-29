"""Write one Windows endpoint or a verified process's 48 kHz stereo PCM to stdout."""
import sys


def processAudio(pid, executable, sink):
    import winaudio
    with winaudio.Capture(name=executable, sample_rate=48000, channels=2) as capture:
        if int(capture.target_pid) != pid:
            raise RuntimeError("The audio session belongs to a different process.")
        while True:
            packet = capture.read_frame(timeout_ms=100)
            if packet:
                sink.write(bytes(packet))
                sink.flush()


def endpointAudio(kind, identifier, sink):
    import numpy as np
    import soundcard
    endpoint = next((d for d in soundcard.all_microphones(include_loopback=True)
                     if d.id == identifier and d.isloopback == (kind == "Out")), None)
    if endpoint is None:
        raise RuntimeError("The selected audio endpoint disconnected.")
    with endpoint.recorder(samplerate=48000, blocksize=960) as recorder:
        while True:
            samples = recorder.record(numframes=960)
            stereo = samples[:, :2]
            if stereo.shape[1] == 1:
                stereo = np.repeat(stereo, 2, axis=1)
            sink.write((np.clip(stereo, -1, 1) * 32767).astype("<i2").tobytes())
            sink.flush()


if __name__ == "__main__":
    mode, value, name = sys.argv[1:]
    if mode == "process":
        processAudio(int(value), name, sys.stdout.buffer)
    elif mode == "endpoint":
        endpointAudio(value, name, sys.stdout.buffer)
    else:
        raise SystemExit("Unknown Windows audio source.")
