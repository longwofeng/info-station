import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from extract_frame import extract


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg is required')
class ExtractFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(tempfile.mkdtemp(prefix='station-frame-test-'))
        cls.video=cls.root/'source.mp4'
        subprocess.run([
            'ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i',
            'testsrc2=size=1280x720:rate=25:duration=4',
            '-c:v','libx264','-pix_fmt','yuv420p','-y',str(cls.video)
        ],check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root,ignore_errors=True)

    def test_actual_timestamp_and_source_resolution_are_preserved(self):
        output=self.root/'frame.png'
        result=extract(self.video,output,1.231)
        self.assertGreaterEqual(result['actual_time'],1.231)
        self.assertLess(result['actual_time'],1.3)
        self.assertEqual((result['source_width'],result['source_height']),(1280,720))
        self.assertEqual((result['width'],result['height']),(1280,720))
        self.assertEqual(result['mime'],'image/png')
        self.assertFalse(result['lossy'])
        self.assertTrue(output.read_bytes().startswith(b'\\x89PNG\\r\\n\\x1a\\n'))
        self.assertTrue(output.with_suffix('.json').is_file())

    def test_time_outside_duration_is_rejected_without_frame(self):
        output=self.root/'outside.png'
        with self.assertRaisesRegex(ValueError,'outside video duration'):
            extract(self.video,output,4.0)
        self.assertFalse(output.exists())

    def test_negative_and_non_finite_times_are_rejected(self):
        for value in (-0.1,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(ValueError):
                extract(self.video,self.root/'invalid.png',value)


if __name__=='__main__':
    unittest.main()
