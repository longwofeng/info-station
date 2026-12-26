"""Compare visual cost on one video. No OCR/network. Keep only the selected boards."""
import json
import math
from pathlib import Path
import subprocess
import sys
import time

video, dest = sys.argv[1:]
root = Path(dest)
duration = float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
                       'format=duration','-of','csv=p=0',video]))
script = str(Path(__file__).with_name('enhanced_review.py'))
for mode in ['six','adaptive','fixed']:
    folder=root/mode
    folder.mkdir(parents=True)
    start=time.monotonic()
    times=[]
    if mode=='six':
        for p in [4,20,40,60,78,94]:
            t=duration*p/100
            times.append(t)
            subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',video,'-frames:v','1',
                            '-vf','scale=960:-2',str(folder/f'{p}.jpg')],check=True)
    else:
        for pos in ([0] if mode=='adaptive' else range(0,math.ceil(duration),180)):
            out=folder/str(pos)
            opts=['--global-scan'] if mode=='adaptive' else ['--start',str(pos),'--seconds',str(min(180,math.ceil(duration-pos)))]
            subprocess.run([sys.executable,script,video,str(out),'--fps','2',*opts],check=True)
            for page in json.loads((out/'index.json').read_text())['pages']:
                times.extend(page['times'])
    files=list(folder.rglob('*.jpg'))
    print(mode,round(time.monotonic()-start,2),'seconds',len(times),'frames',len(files),'images',
          sum(x.stat().st_size for x in files),'bytes',flush=True)
    (folder/'times.json').write_text(json.dumps(times))
