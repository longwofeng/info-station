import sys,wave,subprocess,tempfile,json
from pathlib import Path
import numpy as np
import sherpa_onnx
video,model,out,start,seconds=sys.argv[1:]
start,seconds=int(start),int(seconds)
if start<0 or seconds<1: raise ValueError('invalid interval')
root=Path(model)
r=sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(root/'model.int8.onnx'),tokens=str(root/'tokens.txt'),num_threads=2,use_itn=True)
cues=[]
with tempfile.TemporaryDirectory() as d:
    wav=Path(d)/'clip.wav'
    subprocess.run(['ffmpeg','-v','error','-ss',str(start),'-i',video,'-t',str(seconds),'-ar','16000','-ac','1','-c:a','pcm_s16le',str(wav)],check=True)
    with wave.open(str(wav)) as f:
        for t in range(0,seconds,12):
            samples=np.frombuffer(f.readframes(192000),dtype='<i2').astype('float32')/32768
            if not samples.size: break
            s=r.create_stream()
            s.accept_waveform(16000,samples)
            r.decode_stream(s)
            if s.result.text.strip():
                cues.append(dict(start=start+t,end=start+t+len(samples)/16000,text=s.result.text))
Path(out).write_text(json.dumps(dict(source='SenseVoice',status='SUCCESS' if cues else 'EMPTY_UNCONFIRMED',timing='approximate 12s windows',cues=cues),ensure_ascii=False),encoding='utf8')
