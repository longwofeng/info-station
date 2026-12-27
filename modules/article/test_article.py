import tempfile
import unittest
from pathlib import Path
from providers.wechat import reader
from reading.images import organize, allowed

class ArticleTests(unittest.TestCase):
    def test_short(self):
        a=reader.parse_article('<div id="js_content"><p>短文</p></div>')
        self.assertEqual(a["body"],"短文")
        self.assertTrue(a["found_content"])
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            s='文字\n![一](https://mmbiz.qpic.cn/a)\n![二](https://mmbiz.qpic.cn/b)'
            (p/"article.md").write_text(s,encoding="utf-8")
            a=organize(p)
            self.assertEqual([i["index"] for i in a],[1,2])
            self.assertEqual((p/"article.md").read_text(encoding="utf-8"),s)
    def test_hosts(self):
        self.assertTrue(allowed("https://mmbiz.qpic.cn/a"))
        self.assertFalse(allowed("https://mmbiz.qpic.cn.evil.test/a"))
    def test_upstream(self):
        self.assertEqual(reader.run_self_test(),0)
