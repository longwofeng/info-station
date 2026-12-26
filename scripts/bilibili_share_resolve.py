#!/usr/bin/env python3
"""Resolve Bilibili share text, b23.tv short URLs, and canonical BV URLs safely."""
import argparse,json,re,urllib.request
from urllib.parse import urlsplit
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
        opener=opener or urllib.request.build_opener()
        class SafeRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                target=urlsplit(newurl)
                if target.scheme!="https" or target.hostname not in SHORT_HOSTS|VIDEO_HOSTS:raise ValueError("REDIRECT_HOST_NOT_ALLOWED")
                return super().redirect_request(req,fp,code,msg,headers,newurl)
        if opener is None:raise RuntimeError("unreachable")
        if isinstance(opener,urllib.request.OpenerDirector):
            opener=urllib.request.build_opener(SafeRedirect)
        request=urllib.request.Request(original,headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.bilibili.com/"})
        with opener.open(request,timeout=12) as response:
            resolved=response.geturl()
    else:resolved=original
    parsed=urlsplit(resolved)
    if parsed.hostname not in VIDEO_HOSTS:raise ValueError("NOT_VIDEO_PAGE")
    bvid=BV_RE.search(parsed.path)
    if not bvid:raise ValueError("BVID_NOT_IN_REDIRECT")
    bv=bvid.group()
    return {"original_url":original,"resolved_url":resolved,"bvid":bv,"canonical_url":"https://www.bilibili.com/video/"+bv}

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("share_text");args=ap.parse_args()
    print(json.dumps(resolve(args.share_text),ensure_ascii=False))
