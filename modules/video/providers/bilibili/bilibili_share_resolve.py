#!/usr/bin/env python3
"""Resolve Bilibili share text, b23.tv short URLs, and canonical BV URLs safely."""
import argparse,json,re,urllib.request
from urllib.parse import urlsplit, parse_qs
SHORT_HOSTS={"b23.tv","bili22.cn","bili23.cn","bili33.cn","bili2233.cn"}
VIDEO_HOSTS={"www.bilibili.com","m.bilibili.com","bilibili.com"}
URL_RE=re.compile(r"(?:https?://)?(?:www\.|m\.)?(?:b23\.tv|bili(?:22|23|33|2233)\.cn|bilibili\.com)/[^\s，。！!）)<>]+",re.I)
BV_RE=re.compile(r"BV[0-9A-Za-z]{10}")
AV_RE=re.compile(r"(?:/|^)(?:av)(\d+)",re.I)

def resolve(text,opener=None):
    candidates=URL_RE.findall(text)
    if not candidates:
        m=BV_RE.search(text)
        if m:return {"bvid":m.group(),"canonical_url":"https://www.bilibili.com/video/"+m.group(),"source":"plain_bvid"}
        raise ValueError("NO_BILIBILI_URL")
    original=candidates[0].rstrip(".,;")
    if not original.startswith(("https://","http://")):original="https://"+original
    parsed=urlsplit(original)
    if parsed.scheme!="https" or parsed.hostname not in SHORT_HOSTS|VIDEO_HOSTS:raise ValueError("HOST_NOT_ALLOWED")
    if parsed.hostname in SHORT_HOSTS:
        if opener is None:
            import subprocess
            result = subprocess.check_output([
                "curl", "-q", "-sS", "--max-time", "12", "-o", "/dev/null",
                "-w", "%{http_code} %{redirect_url}", "--", original
            ], text=True)
            status, _, resolved = result.partition(" ")
            if status not in {"301","302","303","307","308"}:
                raise ValueError("SHORTLINK_HTTP_" + status)
        else:
            with opener.open(urllib.request.Request(original), timeout=12) as response:
                resolved=response.geturl()
        target=urlsplit(resolved)
        if target.scheme!="https" or target.hostname not in VIDEO_HOSTS:
            raise ValueError("REDIRECT_HOST_NOT_ALLOWED")
    else:resolved=original
    parsed=urlsplit(resolved)
    if parsed.hostname not in VIDEO_HOSTS:raise ValueError("NOT_VIDEO_PAGE")
    bvid=BV_RE.search(parsed.path)
    if not bvid:raise ValueError("BVID_NOT_IN_REDIRECT")
    bv=bvid.group()
    parts=parse_qs(parsed.query,keep_blank_values=True).get("p",["1"])
    if len(parts)!=1 or not re.fullmatch(r"[1-9][0-9]*",parts[0]): raise ValueError("INVALID_PART")
    part=int(parts[0])
    return {"original_url":original,"resolved_url":resolved,"bvid":bv,"canonical_url":"https://www.bilibili.com/video/"+bv+("?p="+str(part) if part!=1 else ""), "page":part}

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("share_text");args=ap.parse_args()
    print(json.dumps(resolve(args.share_text),ensure_ascii=False))
