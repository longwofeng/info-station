import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.storage import reuse_frame_video


class ReuseFrameVideo(unittest.TestCase):
    def test_restores_only_the_exact_successful_video_fetcher_artifact(self):
        info=dict(head_branch='main',path='.github/workflows/video-fetcher.yml',
                  event='workflow_dispatch',conclusion='success')
        with tempfile.TemporaryDirectory() as root:
            old=Path.cwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ,{'REUSE_RUN':'123','GITHUB_REPOSITORY':'owner/repo'}):
                    def run(args,check=False,stdout=None):
                        if args[:3]==['gh','run','download']:
                            target=Path(args[-1])
                            target.mkdir(parents=True,exist_ok=True)
                            (target/'video.mp4').write_bytes(b'video-source')
                        return subprocess.CompletedProcess(args,0)
                    with patch.object(reuse_frame_video.subprocess,'check_output',
                                      return_value=json.dumps(info)),patch.object(
                                      reuse_frame_video.subprocess,'run',side_effect=run) as mocked:
                        reuse_frame_video.main()
                self.assertEqual(Path('output/video.mp4').read_bytes(),b'video-source')
                self.assertTrue(any(x.args[0][:4]==['gh','run','download','123'] for x in mocked.call_args_list))
            finally:
                os.chdir(old)

    def test_rejects_wrong_branch_workflow_or_conclusion_before_download(self):
        variants=[
            dict(head_branch='default-test',path='.github/workflows/video-fetcher.yml',event='workflow_dispatch',conclusion='success'),
            dict(head_branch='main',path='.github/workflows/other.yml',event='workflow_dispatch',conclusion='success'),
            dict(head_branch='main',path='.github/workflows/video-fetcher.yml',event='workflow_dispatch',conclusion='failure'),
        ]
        for info in variants:
            with self.subTest(info=info),patch.dict(os.environ,{'REUSE_RUN':'123','GITHUB_REPOSITORY':'owner/repo'}),patch.object(
                reuse_frame_video.subprocess,'check_output',return_value=json.dumps(info)),patch.object(
                reuse_frame_video.subprocess,'run') as mocked:
                with self.assertRaisesRegex(ValueError,'source run is not'):
                    reuse_frame_video.main()
                mocked.assert_not_called()

    def test_rejects_invalid_run_id_without_github_access(self):
        with patch.dict(os.environ,{'REUSE_RUN':'../123','GITHUB_REPOSITORY':'owner/repo'}),patch.object(
            reuse_frame_video.subprocess,'check_output') as mocked:
            with self.assertRaisesRegex(ValueError,'source run ID'):
                reuse_frame_video.main()
            mocked.assert_not_called()


if __name__=='__main__':
    unittest.main()
