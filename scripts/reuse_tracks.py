"""Reuse an exact prior sampling interval when only presentation changes."""
import json
import os
import shutil
import subprocess
from pathlib import Path


def restore():
    env = os.environ
    if env.get('REUSED') != 'true':
        return
    run = env['REUSE']
    folder = Path('prior/enhanced')
    subprocess.run(['gh','run','download',run,'-n','review','-D','prior'],check=True)
    if not (folder/'index.json').is_file():
        return
    meta = json.loads((folder/'index.json').read_text())
    mode = env.get('LEVEL') or 'L3'
    if meta.get('mode') != mode:
        return
    if mode == 'L3' and (meta['start'] != int(env['START']) or
                         meta['end'] != int(env['START'])+int(env['LENGTH'])):
        return
    rate = float(env['FPS'])
    with open(env['GITHUB_ENV'],'a') as output:
        for flag,name in [('OCR','ocr'),('SPEECH','asr')]:
            path = folder/(name+'.json')
            if env[flag]!='true' or not path.is_file():
                continue
            if name=='ocr' and meta['fps'] != (max(2,rate) if mode=='L2' else rate):
                continue
            json.loads(path.read_text())
            shutil.copyfile(path,'saved-'+path.name)
            print('CACHED_'+flag+'=true',file=output)
            print('Reusing',name,'from',run)


if __name__=='__main__':
    restore()
