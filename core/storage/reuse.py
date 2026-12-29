"""Restore trusted same-video inputs, otherwise let the normal fetch run."""
import json
import os
import re
import subprocess
from urllib.parse import urlsplit, parse_qs
from pathlib import Path


def restore():
    run=os.environ['REUSE']
    if not re.fullmatch('[0-9]+',run):
        return
    info=json.loads(subprocess.check_output(['gh','api',f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}"]))
    if (info['head_branch']!='main' or info['event'] not in ('push','workflow_dispatch')
            or info['path']!='.github/workflows/video-fetcher.yml' or info['conclusion']!='success'):
        return
    subprocess.run(['gh','run','download',run,'-n','fetched-video','-D','restored'],check=True)
    root=Path('restored')
    meta=json.loads((root/'video-metadata.json').read_text())
    if meta['bvid']!=re.search(r'BV[0-9A-Za-z]{10}',os.environ['VF_URL'])[0]:
        return
    import urllib.request
    part=int(parse_qs(urlsplit(os.environ['VF_URL']).query).get('p',['1'])[0])
    req=urllib.request.Request('https://api.bilibili.com/x/web-interface/view?bvid='+meta['bvid'],headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.bilibili.com/'})
    with urllib.request.urlopen(req,timeout=12) as response:
        data=json.load(response)
    selected=next((p for p in (data.get('data') or {}).get('pages',[]) if p.get('page')==part),None)
    if not selected or not meta.get('cid') or str(meta['cid'])!=str(selected.get('cid')): return
    report=root/'subtitles/native-subtitles-report.json'
    if (root/'subtitles').exists():
        try:
            native=json.loads(report.read_text())
            if str(native.get('cid'))!=str(meta['cid']): raise ValueError('subtitle CID mismatch')
        except (OSError,ValueError):
            import shutil
            shutil.rmtree(root/'subtitles')
    subprocess.run(['ffprobe','-v','error',str(root/'video.mp4')],check=True)
    root.rename('output')
    with open(os.environ['GITHUB_ENV'],'a') as f:
        print('REUSED=true',file=f)
        if list(Path('output/subtitles').glob('*.srt')):
            print('SUBS=true',file=f)
    print('Restored video and available native tracks from',run)


if __name__=='__main__':
    try:
        restore()
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        print('Reuse unavailable; normal fetch:',type(exc).__name__)
