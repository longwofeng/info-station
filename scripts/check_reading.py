"""Small silent regression: local change, static anchors, segment boundaries and text."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from timeline import build

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    video=root/'test.mp4'
    folder=root/'enhanced'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',
        "color=black:s=480x320:r=10:d=65,drawbox=x=40:y=50:w=60:h=30:color=white:t=fill:enable='between(t,22,24)'",
        str(video)],check=True)
    subprocess.run([sys.executable,str(Path(__file__).with_name('enhanced_review.py')),
                    str(video),str(folder),'--global-scan'],check=True)
    (root/'subtitles').mkdir()
    (root/'subtitles/subtitle-ai-zh.json').write_text(json.dumps({'body':[
        {'from':59,'to':61,'content':'Hello!'}]}))
    (folder/'ocr.json').write_text(json.dumps([dict(start=59,end=60,text='hello')]))
    (folder/'asr.json').write_text(json.dumps(dict(cues=[dict(start=58,end=62,text='Hello')])))
    build(root)
    index=json.loads((folder/'index.json').read_text())
    times=[t for p in index['pages'] for t in p['times']]
    assert 22 in times and 24.5 in times and len(times)<20 and times[-1]==64.5
    assert len(index['segments'])==2
    for seg in index['segments']:
        cues=[e for e in json.loads((folder/seg['file']).read_text()) if 'text' in e]
        assert len(cues)==1 and len(cues[0]['sources'])==3
