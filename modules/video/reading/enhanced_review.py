"""V2 offline clip: python scripts/enhanced_review.py VIDEO NEW_DIR [--ocr]."""
import argparse,json,subprocess,math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def extract_selected_frames(video, out, start, rate, ids, size):
    # Bound FFmpeg's select expression length while preserving chronological frame IDs.
    for offset in range(0, len(ids), 24):
        batch = ids[offset:offset + 24]
        expression = '+'.join(f'eq(n,{i})' for i in batch)
        pattern = out / f'batch-{offset:06d}-%03d.jpg'
        filters = [f'fps={rate}:round=up', f"select='{expression}'",
                   f'scale={size}:{size}:force_original_aspect_ratio=decrease']
        subprocess.run(['ffmpeg','-v','error','-ss',str(start),'-i',video,
                        '-vf',','.join(filters),'-fps_mode','passthrough',
                        '-frames:v',str(len(batch)),str(pattern)],check=True)
        produced = sorted(out.glob(f'batch-{offset:06d}-*.jpg'))
        if len(produced) != len(batch):
            raise ValueError(f'incomplete frame batch: {len(produced)}/{len(batch)}')
        for j, path in enumerate(produced):
            path.rename(out / f'f{offset+j+1:06d}.jpg')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('video')
    p.add_argument('out',type=Path)
    p.add_argument('--ocr',action='store_true')
    p.add_argument('--fps',type=float,choices=[0.5,1,2,3,5,10],default=1)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--grid',choices=['auto','2x2','2x3','3x3','4x4'],default='auto')
    p.add_argument('--seconds',type=int,default=60)
    p.add_argument('--global-scan',action='store_true')
    a=p.parse_args()
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,duration:format=duration','-of','json',a.video]))
    stream=next(x for x in probe['streams'] if x['codec_type']=='video')
    duration=float(stream.get('duration',probe['format']['duration']))
    if a.global_scan:
        a.start=0
        a.seconds=duration
    if not a.global_scan and (not 1<=a.seconds<=360 or a.seconds*a.fps>360): p.error('select a shorter clip or lower fps')
    grid=a.grid if a.grid!='auto' else ('4x4' if a.seconds*a.fps>90 or Path(a.video).stat().st_size>=50*1024**2 else '3x3')
    cols,rows=map(int,grid.split('x'))
    n=cols*rows
    if a.start<0: p.error('negative start')
    a.out.mkdir(parents=True)
    rate=a.fps
    stats={}
    filters=[f'fps={rate}:round=up']
    if a.global_scan:
        from adaptive import select
        rate,count,visual,words=select(a.video,a.start,a.seconds,rate,a.ocr)
        stats=dict(inspected=count,visual=len(visual),ocr_candidates=len(words))
        ids=sorted(set(visual+words))
        if not ids: raise ValueError('empty video')
        filters=None
    size=800 if a.global_scan and not a.ocr else 1080
    if a.global_scan:
        extract_selected_frames(a.video,a.out,a.start,rate,ids,size)
    else:
        filters.append(f'scale={size}:{size}:force_original_aspect_ratio=decrease')
        subprocess.run(['ffmpeg','-v','error','-ss',str(a.start),'-i',a.video,'-vf',','.join(filters),'-fps_mode','passthrough','-frames:v',str(max(1,math.ceil(a.seconds*rate))),str(a.out/'f%06d.jpg')],check=True)
    files=sorted(a.out.glob('f*.jpg'))
    if not a.global_scan:
        ids=visual=words=list(range(len(files)))
    by_id=dict(zip(ids,files,strict=True))
    frames=[by_id[i] for i in visual]
    times_all=[round(a.start+i/rate,3) for i in visual]
    if not frames: raise ValueError('empty clip')
    with Image.open(frames[0]) as img:
        ratio=img.width/img.height
        if a.grid=='auto':
            dense=grid=='4x4'
            if ratio>1.2: grid='3x5' if dense else '2x4'
            elif ratio<1/1.2: grid='5x3' if dense else '4x2'
            cols,rows=map(int,grid.split('x'))
            n=cols*rows
        factor=min(1 if a.global_scan else 10,2048/(cols*img.width),1920/(rows*img.height))
        w,h=max(1,int(img.width*factor)),max(1,int(img.height*factor))
    font=ImageFont.truetype('DejaVuSans.ttf',24)
    meta=dict(aspect=ratio,requested=a.grid,grid=grid,fps=rate,mode="L2" if a.global_scan else "L3",stats=stats,end=min(duration,a.start+a.seconds),start=a.start,frames=len(frames),pages=[])
    for i in range(0,len(frames),n):
        sheet=Image.new('RGB',(cols*w,rows*(h+32)))
        draw=ImageDraw.Draw(sheet)
        times=[]
        for j,path in enumerate(frames[i:i+n]):
            x,y=j%cols*w,j//cols*(h+32)
            with Image.open(path) as im:
                sheet.paste(im.resize((w,h)),(x,y))
            times.append(times_all[i+j])
            draw.text((x+4,y+h),f'{times[-1]:.3f}s',font=font,fill='white')
        name=f'board-{i//n:03}.jpg'
        sheet.save(a.out/name,quality=78 if a.global_scan else 90)
        meta['pages'].append(dict(file=name,times=times))
    (a.out/'index.json').write_text(json.dumps(meta))
    if a.ocr:
        from rapidocr_onnxruntime import RapidOCR
        engine=RapidOCR()
        cues=[]
        for i in words:
            path=by_id[i]
            rows,_=engine(str(path))
            line=' '.join(r[1] for r in rows or [])
            t=a.start+i/rate
            end=min(duration,t+1/rate)
            if line:
                if cues and cues[-1]['text']==line and abs(cues[-1]['end']-t)<0.001:
                    cues[-1]['end']=end
                else:
                    cues.append(dict(start=t,end=end,text=line))
        (a.out/'ocr.json').write_text(json.dumps(cues,ensure_ascii=False),encoding='utf8')
    for path in files: path.unlink()

if __name__=='__main__': main()
