#!/usr/bin/env python3
import unittest
from bilibili_share_resolve import resolve

class FakeResponse:
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def geturl(self):return "https://www.bilibili.com/video/BV1knSMzvEic/?spm_id_from=share"

class FakeOpener:
    def open(self,request,timeout):return FakeResponse()

class ResolveTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(resolve("bilibili.com/video/BV1knSMzvEic/?spm_id_from=abc")["bvid"],"BV1knSMzvEic")
    def test_share_text(self):
        self.assertEqual(resolve("分享视频 https://b23.tv/abc1234 复制打开",FakeOpener())["canonical_url"],"https://www.bilibili.com/video/BV1knSMzvEic")
    def test_plain_bvid(self):
        self.assertEqual(resolve("BV1knSMzvEic")["bvid"],"BV1knSMzvEic")
    def test_no_url(self):
        with self.assertRaises(ValueError):resolve("just a title")
if __name__=="__main__":unittest.main()
