"""V2 offline clip: python scripts/enhanced_review.py VIDEO NEW_DIR [--ocr]."""
import argparse,json,subprocess
from pathlib import Path
from PIL import Image, ImageDraw

def main():
    p=argparse.ArgumentParser()
    p.add_argument('video')
    p.add_argument('out',type=Path)
    p.add_argument('--ocr',action='store_true')
    p.add_argument('--fps',type=int,choices=[1,2,3,10],default=3)
    p.add_argument('--start',type=int,default=0)
    a=p.parse_args()
    if a.start<0: p.error('negative start')
    a.out.mkdir(parents=True)
    subprocess.run(['ffmpeg','-v','error','-ss',str(a.start),'-i',a.video,'-t','60','-vf',f'fps={a.fps},scale=800:-2','-frames:v','180',str(a.out/'f%04d.jpg')],check=True)
    frames=sorted(a.out.glob('f*.jpg'))
    if not frames: raise ValueError('empty clip')
    for i in range(0,len(frames),12):
        sheet=Image.new('RGB',(1600,960))
        draw=ImageDraw.Draw(sheet)
        for j,path in enumerate(frames[i:i+12]):
            x,y=j%4*400,j//4*320
            with Image.open(path) as im:
                im.thumbnail((400,298))
                sheet.paste(im,(x+(400-im.width)//2,y))
            draw.text((x+6,y+300),f'{a.start+(i+j)/a.fps:.3f}s',fill='white')
        sheet.save(a.out/f'board-{i//12:03}.jpg',quality=90)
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
