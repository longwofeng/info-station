"""Restore the exact source task's fetched-video artifact for a one-frame request."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def main():
    run=os.environ.get('REUSE_RUN','')
    if not re.fullmatch(r'[0-9]+',run):
        raise ValueError('source run ID is invalid')
    info=json.loads(subprocess.check_output([
        'gh','api',f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"
    ],text=True))
    if (info.get('head_branch')!='main'
            or info.get('path')!='.github/workflows/video-fetcher.yml'
            or info.get('event') not in ('push','workflow_dispatch')
            or info.get('conclusion')!='success'):
        raise ValueError('source run is not a successful video-fetcher run on main')
    root=Path('restored-frame-source')
    shutil.rmtree(root,ignore_errors=True)
    subprocess.run(['gh','run','download',run,'-n','fetched-video','-D',str(root)],check=True)
    video=root/'video.mp4'
    if not video.is_file() or not 0<video.stat().st_size<=512*1024*1024:
        raise ValueError('source video is missing or exceeds 512 MiB')
    subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                    'stream=width,height','-of','json',str(video)],check=True,
                   stdout=subprocess.DEVNULL)
    Path('output').mkdir(exist_ok=True)
    shutil.copyfile(video,'output/video.mp4')
    print('Restored exact fetched-video artifact from source run',run)


if __name__=='__main__':
    main()
