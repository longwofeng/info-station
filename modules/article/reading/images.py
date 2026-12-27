"""Ordered image manifest; optional bounded downloads from WeChat image CDN."""
import json
import re
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path

PATTERN = re.compile(r"!\[([^\]]*)\]\((https?://[^)]+)\)")
HOSTS = {"mmbiz.qpic.cn", "mmbiz.qlogo.cn"}
LIMIT = 8 * 1024 * 1024

def allowed(url):
    p = urlsplit(url)
    return p.scheme == "https" and (p.hostname in HOSTS or (p.hostname == 'res.wx.qq.com' and p.path.startswith('/t/wx_fed/we-emoji/'))) and not p.username and not p.password and p.port in (None, 443)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def organize(out, download=False):
    out = Path(out)
    md = (out / "article.md").read_text(encoding="utf-8")
    manifest = []
    total = 0
    opener = urllib.request.build_opener(NoRedirect())
    def replace(match):
        nonlocal total
        alt, url = match.groups()
        item = {"index": len(manifest)+1, "alt": alt, "url": url, "status": "not_requested"}
        manifest.append(item)
        if download:
            try:
                if not allowed(url):
                    raise ValueError("unsupported image host")
                if total >= 32*1024*1024 or len(manifest)>40:
                    raise ValueError("image budget exhausted")
                req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0","Referer":"https://mp.weixin.qq.com/"})
                with opener.open(req, timeout=10) as r:
                    kind = r.headers.get_content_type()
                    ext = {"image/jpeg":"jpg","image/png":"png","image/gif":"gif","image/webp":"webp"}.get(kind)
                    if not ext:
                        raise ValueError("unsupported image type")
                    data = r.read(min(LIMIT,32*1024*1024-total)+1)
                    if not data or len(data)>min(LIMIT,32*1024*1024-total):
                        raise ValueError("image size limit")
                name = f"images/{item['index']:03d}.{ext}"
                (out/"images").mkdir(exist_ok=True)
                (out/name).write_bytes(data)
                total += len(data)
                item.update(status="downloaded",path=name,bytes=len(data))
                return f"![{alt}]({name})"
            except Exception as e:
                item.update(status="failed",error=str(e))
        return match.group(0)
    md = PATTERN.sub(replace, md)
    (out/"article.md").write_text(md,encoding="utf-8")
    (out/"images.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    return manifest
