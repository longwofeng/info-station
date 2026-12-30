import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from core.storage import reuse_frame_video
from extract_frame import extract


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg is required')
class FramePipeline(unittest.TestCase):
    def test_restore_exact_artifact_then_decode_native_frame(self):
        with tempfile.TemporaryDirectory(prefix='station-frame-pipeline-') as tmp:
            root=Path(tmp)
            source=root/'source.mp4'
            subprocess.run([
                'ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i',
                'testsrc2=size=1600x900:rate=30:duration=5',
                '-c:v','libx264','-pix_fmt','yuv420p','-y',str(source)
            ],check=True)
            info=dict(head_branch='main',path='.github/workflows/video-fetcher.yml',
                      event='workflow_dispatch',conclusion='success')
            old=Path.cwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ,{'REUSE_RUN':'98765','GITHUB_REPOSITORY':'owner/repo'}):
                    real_check_output=subprocess.check_output
                    real_run=subprocess.run
                    def check_output(args,**kwargs):
                        if args[:2]==['gh','api']:
                            return json.dumps(info)
                        return real_check_output(args,**kwargs)
                    def run(args,*pos,**kwargs):
                        if args[:3]==['gh','run','download']:
                            target=Path(args[-1])
                            target.mkdir(parents=True,exist_ok=True)
                            shutil.copyfile(source,target/'video.mp4')
                            return subprocess.CompletedProcess(args,0)
                        return real_run(args,*pos,**kwargs)
                    with patch.object(reuse_frame_video.subprocess,'check_output',side_effect=check_output),patch.object(
                        reuse_frame_video.subprocess,'run',side_effect=run):
                        reuse_frame_video.main()
                restored=Path('output/video.mp4')
                self.assertEqual(restored.read_bytes(),source.read_bytes())
                frame=Path('output/frames/frame.png')
                meta=extract(restored,frame,2.017)
                self.assertEqual((meta['source_width'],meta['source_height']),(1600,900))
                self.assertEqual((meta['width'],meta['height']),(1600,900))
                self.assertGreaterEqual(meta['actual_time'],2.017)
                self.assertLess(meta['actual_time'],2.1)
                self.assertTrue(frame.read_bytes().startswith(b'\\x89PNG\\r\\n\\x1a\\n'))
            finally:
                os.chdir(old)


if __name__=='__main__':
    unittest.main()
