import json
import tempfile
import unittest
from pathlib import Path

from core.storage.write_reuse_stats import build_stats, write_stats


class ReuseStats(unittest.TestCase):
    def test_new_video_has_no_reuse_or_frame_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'video.mp4').write_bytes(b'video')
            stats = build_stats(root, {})
        self.assertEqual(stats, dict(schema=1, video_reused=False,
                         ocr_track_reused=False, speech_track_reused=False,
                         frame_extraction_succeeded=False))

    def test_video_and_text_track_reuse_require_explicit_success_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'video.mp4').write_bytes(b'video')
            stats = build_stats(root, dict(REUSED='true', CACHED_OCR='true', CACHED_SPEECH='false'))
        self.assertTrue(stats['video_reused'])
        self.assertTrue(stats['ocr_track_reused'])
        self.assertFalse(stats['speech_track_reused'])
        self.assertFalse(stats['frame_extraction_succeeded'])

    def test_frame_only_counts_source_reuse_and_only_a_verified_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'video.mp4').write_bytes(b'video')
            (root / 'frames').mkdir()
            (root / 'frames' / 'frame.png').write_bytes(b'png')
            (root / 'frames' / 'frame.json').write_text(json.dumps({'frame_file':'frame.png','actual_time':2.0}))
            stats = build_stats(root, dict(FRAME_ONLY='true'))
        self.assertTrue(stats['video_reused'])
        self.assertTrue(stats['frame_extraction_succeeded'])

    def test_frame_only_without_source_or_frame_does_not_claim_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stats = build_stats(root, dict(FRAME_ONLY='true'))
            written = write_stats(root, dict(FRAME_ONLY='true'))
            self.assertEqual(json.loads((root / 'reuse-stats.json').read_text()), written)
        self.assertFalse(stats['video_reused'])
        self.assertFalse(stats['frame_extraction_succeeded'])


if __name__ == '__main__':
    unittest.main()
