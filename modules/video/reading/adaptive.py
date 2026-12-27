"""Low resolution inspection, bounded selection per minute, independent OCR samples."""
import subprocess
import numpy as np


def select(video, start, seconds, fps, ocr):
    rate = max(2, fps)
    cmd = ['ffmpeg','-v','error','-ss',str(start),'-i',video,'-t',str(seconds),
           '-vf',f'fps={rate}:round=up,scale=160:96:flags=area,format=gray',
           '-f','rawvideo','-pix_fmt','gray','-']
    chosen, words = [], []
    anchor = last = previous = None
    candidates = []
    count = 0

    def flush():
        # Keep a time anchor every 10–20 seconds, then the strongest changes.
        for out, slot, limit in [(chosen, 1, 18), (words, 2, 12)]:
            if out is words and not ocr:
                continue
            keep = {}
            for row in candidates:
                keep.setdefault(int(row[0]/rate)//(20 if slot==1 else 10), row[0])
            ids = set(keep.values())
            for row in sorted(candidates,key=lambda r:-r[slot]):
                if len(ids)>=limit or row[slot]<1:
                    break
                ids.add(row[0])
            out.extend(sorted(ids))
        candidates.clear()

    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        while True:
            data = proc.stdout.read(160*96)
            if not data:
                break
            frame = np.frombuffer(data,np.uint8).reshape(96,160).astype('int16')
            i = count
            count += 1
            if i and i % (60*rate)==0:
                flush()
                anchor = None
            if anchor is None:
                anchor = previous = frame
                last = i
            delta = np.abs(frame-anchor)
            tiles = delta.reshape(6,16,10,16).mean(axis=(1,3))
            motion = max(delta.mean()/12, tiles.max()/45)
            local = np.abs(frame-previous).reshape(6,16,10,16).mean(axis=(1,3)).max()/18
            previous = frame
            if motion>=1 or i-last>=10*rate:
                anchor,last = frame,i
            else:
                motion = 0
            candidates.append((i,motion,local))
        if proc.wait():
            raise RuntimeError('inspection failed')
    flush()
    if count:
        chosen = sorted(set(chosen+[count-1]))
    return rate,count,chosen,words
