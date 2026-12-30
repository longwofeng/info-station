"""Extract one source-resolution video frame and record its actual presentation timestamp."""
import argparse
import json
import math
import re
import subprocess
from pathlib import Path


def probe(video):
    raw=subprocess.check_output([
        'ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=width,height:format=duration',
        '-of','json',str(video)
    ],text=True)
    data=json.loads(raw)
    streams=data.get('streams') or []
    if not streams:
        raise ValueError('video has no video stream')
    width,height=streams[0].get('width'),streams[0].get('height')
    duration=float(data.get('format',{}).get('duration') or 0)
    if not all(type(x) is int and x>0 for x in (width,height)) or not math.isfinite(duration) or duration<=0:
        raise ValueError('video dimensions or duration unavailable')
    return width,height,duration


def extract(video,out,requested):
    requested=float(requested)
    if not math.isfinite(requested) or requested<0:
        raise ValueError('time must be a finite non-negative number')
    video=Path(video)
    out=Path(out)
    if not video.is_file() or video.stat().st_size<=0:
        raise ValueError('video source is missing or empty')
    sw,sh,duration=probe(video)
    if requested>=duration:
        raise ValueError('requested time is outside video duration')
    out.parent.mkdir(parents=True,exist_ok=True)
    expression=f"select='gte(t,{requested:.6f})',showinfo"
    proc=subprocess.run([
        'ffmpeg','-hide_banner','-loglevel','info','-noautorotate','-i',str(video),
        '-vf',expression,'-fps_mode','passthrough','-frames:v','1',
        '-y',str(out)
    ],capture_output=True,text=True)
    if proc.returncode or not out.is_file() or out.stat().st_size<=0:
        raise ValueError('no decodable frame at or after requested time')
    match=re.search(r'pts_time:([0-9]+(?:\\.[0-9]+)?)',proc.stderr)
    if not match:
        out.unlink(missing_ok=True)
        raise ValueError('FFmpeg did not report the selected frame timestamp')
    actual=float(match.group(1))
    if not math.isfinite(actual) or actual+1e-6<requested or actual>=duration+1:
        out.unlink(missing_ok=True)
        raise ValueError('selected frame timestamp is outside the requested interval')
    image_probe=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=width,height','-of','json',str(out)
    ],text=True))
    image_stream=(image_probe.get('streams') or [{}])[0]
    width,height=image_stream.get('width'),image_stream.get('height')
    if (width,height)!=(sw,sh):
        out.unlink(missing_ok=True)
        raise ValueError('extracted frame resolution differs from source video')
    result=dict(requested_time=round(requested,6),actual_time=round(actual,6),
                source_width=sw,source_height=sh,width=width,height=height,
                frame_file=out.name,mime='image/png',lossy=False,
                extraction='ffmpeg-source-frame')
    out.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument('video')
    p.add_argument('output')
    p.add_argument('time',type=float)
    a=p.parse_args()
    try:
        print(json.dumps(extract(a.video,a.output,a.time),ensure_ascii=False))
    except Exception as exc:
        error_path=Path(a.output).with_suffix('.json')
        error_path.parent.mkdir(parents=True,exist_ok=True)
        error_path.write_text(json.dumps(dict(status='error',error=str(exc)[:160]),ensure_ascii=False),encoding='utf-8')
        raise


if __name__=='__main__':
    main()
