"""V2 offline clip: python scripts/enhanced_review.py VIDEO NEW_DIR [--ocr]."""
import argparse,json,subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def main():
    p=argparse.ArgumentParser()
    p.add_argument('video')
    p.add_argument('out',type=Path)
    p.add_argument('--ocr',action='store_true')
    p.add_argument('--fps',type=float,choices=[0.5,1,2,3,5,10],default=1)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--grid',choices=['auto','2x2','2x3','3x3','4x4'],default='auto')
    p.add_argument('--seconds',type=int,default=60)
    a=p.parse_args()
    if not 1<=a.seconds<=360 or a.seconds*a.fps>360: p.error('select a shorter clip or lower fps')
    grid=a.grid if a.grid!='auto' else ('4x4' if a.seconds*a.fps>90 or Path(a.video).stat().st_size>=50*1024**2 else '3x3')
    cols,rows=map(int,grid.split('x'))
    n=cols*rows
    if a.start<0: p.error('negative start')
    a.out.mkdir(parents=True)
    subprocess.run(['ffmpeg','-v','error','-ss',str(a.start),'-i',a.video,'-t',str(a.seconds),'-vf',f'fps={a.fps},scale=1080:1080:force_original_aspect_ratio=decrease','-frames:v','360',str(a.out/'f%04d.jpg')],check=True)
    frames=sorted(a.out.glob('f*.jpg'))
    if not frames: raise ValueError('empty clip')
    with Image.open(frames[0]) as img:
        ratio=img.width/img.height
        if a.grid=='auto':
            dense=grid=='4x4'
            if ratio>1.2: grid='3x5' if dense else '2x4'
            elif ratio<1/1.2: grid='5x3' if dense else '4x2'
            cols,rows=map(int,grid.split('x'))
            n=cols*rows
        factor=min(2048/(cols*img.width),1920/(rows*img.height))
        w,h=max(1,int(img.width*factor)),max(1,int(img.height*factor))
    font=ImageFont.truetype('DejaVuSans.ttf',24)
    meta=dict(aspect=ratio,requested=a.grid,grid=grid,fps=a.fps,start=a.start,frames=len(frames),pages=[])
    for i in range(0,len(frames),n):
        sheet=Image.new('RGB',(cols*w,rows*(h+32)))
        draw=ImageDraw.Draw(sheet)
        times=[]
        for j,path in enumerate(frames[i:i+n]):
            x,y=j%cols*w,j//cols*(h+32)
            with Image.open(path) as im:
                sheet.paste(im.resize((w,h)),(x,y))
            times.append(round(a.start+(i+j)/a.fps,3))
            draw.text((x+4,y+h),f'{times[-1]:.3f}s',font=font,fill='white')
        name=f'board-{i//n:03}.jpg'
        sheet.save(a.out/name,quality=90)
        meta['pages'].append(dict(file=name,times=times))
    (a.out/'index.json').write_text(json.dumps(meta))
    if a.ocr:
        from rapidocr_onnxruntime import RapidOCR
        engine=RapidOCR()
        cues=[]
        for i,path in enumerate(frames):
            rows,_=engine(str(path))
            line=' '.join(r[1] for r in rows or [])
            t=a.start+i/a.fps
            if line:
                if cues and cues[-1]['text']==line and abs(cues[-1]['end']-t)<0.001:
                    cues[-1]['end']=t+1/a.fps
                else:
                    cues.append(dict(start=t,end=t+1/a.fps,text=line))
        (a.out/'ocr.json').write_text(json.dumps(cues,ensure_ascii=False),encoding='utf8')
    for path in frames: path.unlink()

if __name__=='__main__': main()
