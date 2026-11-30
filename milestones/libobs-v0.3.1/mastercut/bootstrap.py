import argparse
from dataclasses import replace
from pathlib import Path
from .config import Config
from .storage import Storage


def prepare(base, runtime, ffmpeg, ffprobe):
    base=Path(base).resolve();base.mkdir(parents=True,exist_ok=True)
    path=base/'mastercut.json'
    if path.exists():
        config=replace(Config.load(path),runtime=str(Path(runtime).resolve()),ffmpeg=ffmpeg,ffprobe=ffprobe)
    else:
        config=Config(root=str(Path.home()/'Videos'/'MasterCutNative'),runtime=str(Path(runtime).resolve()),ffmpeg=ffmpeg,ffprobe=ffprobe)
    config.save(path)
    Storage(config.root,config.min_free_mb)
    return path


def main():
    parser=argparse.ArgumentParser()
    for name in ('base','runtime','ffmpeg','ffprobe'):parser.add_argument('--'+name,required=True)
    args=parser.parse_args()
    print(prepare(args.base,args.runtime,args.ffmpeg,args.ffprobe))


if __name__=='__main__':main()
