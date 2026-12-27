"""Time-addressed, source-preserving reading index."""
import json
import re
from pathlib import Path


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def build(root):
    folder = root/'enhanced'
    index = read(folder/'index.json', {})
    start, end = index['start'], index['end']
    events = []
    for p in index['pages']:
        for cell,t in enumerate(p['times']):
            events.append(dict(start=t,end=t,board=p['file'],cell=cell))
    tracks = {}
    for path in sorted((root/'subtitles').glob('subtitle-*.json')):
        tracks[path.stem] = [dict(start=c['from'],end=c['to'],text=c['content'])
                             for c in read(path,{}).get('body',[])]
    if (folder/'ocr.json').exists():
        tracks['ocr'] = read(folder/'ocr.json',[])
    if (folder/'asr.json').exists():
        tracks['asr'] = read(folder/'asr.json',{})['cues']
    recent = {}
    counts = {}
    for src,cues in tracks.items():
        counts[src] = 0
        for c in cues:
            left,right = max(start,float(c['start'])),min(end,float(c['end']))
            if right<=left:
                continue
            counts[src]+=1
            text=c['text'].strip()
            key=re.sub(r'[\s，。！？,.!?]+','',text.casefold()) or text
            old=recent.get(key)
            if old and old['end']>=left and old['start']<=right:
                old['start']=min(old['start'],left)
                old['end']=max(old['end'],right)
                if src not in old['sources']:
                    old['sources'].append(src)
            else:
                recent[key]=dict(start=left,end=right,text=text,sources=[src])
                events.append(recent[key])
    events.sort(key=lambda e:e['start'])
    index['tracks']=counts
    index['segments']=[]
    cursor=start
    while cursor<end:
        stop=min(cursor+60,end)
        part=[e for e in events if e['start']<stop and (e['start']>=cursor or e['end']>cursor)]
        name=f'segment-{int(cursor):06d}.json'
        (folder/name).write_text(json.dumps(part,ensure_ascii=False))
        index['segments'].append(dict(start=cursor,end=stop,file=name,
            boards=sorted({e['board'] for e in part if 'board' in e})))
        cursor=stop
    (folder/'index.json').write_text(json.dumps(index))
    print('Reading:',index['mode'],index['frames'],index['stats'],counts,len(index['segments']),
          'segments, board bytes',sum(p.stat().st_size for p in folder.glob('board*.jpg')))


if __name__=='__main__':
    build(Path('output'))
