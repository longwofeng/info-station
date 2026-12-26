#!/usr/bin/env python3
"""Bilibili browser-based video-only fetch plus metadata, single browser visit."""
import argparse, datetime, json, os, re, time, urllib.request
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

def fetch(url, out):
    match=re.search(r'BV[0-9A-Za-z]{10}',url)
    if not match: raise ValueError('BVID_REQUIRED')
    bvid=match.group(0)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    report={'bvid':bvid,'video_complete':False,'metadata_complete':False,'audio_downloaded':False}
    urls=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
        page=browser.new_page(locale='zh-CN')
        def response(r):
            try:
                if 'playurl' in urlparse(r.url).path and r.status==200:
                    data=r.json().get('data') or {}
                    for v in (data.get('dash') or {}).get('video') or []:
                        u=v.get('baseUrl') or v.get('base_url')
                        if u: urls.append(u)
            except Exception: pass
        page.on('response',response)
        response=page.goto('https://www.bilibili.com/video/'+bvid,wait_until='domcontentloaded',timeout=45000)
        report['page_status']=response.status if response else None
        page.wait_for_timeout(3000)
        initial=None;playinfo=None
        for attempt in range(5):
            try:
                initial=page.evaluate('() => {let x=window.__INITIAL_STATE__; return x && (x.videoData || x.videoInfo) || null}')
                playinfo=page.evaluate('() => {let x=window.__playinfo__; return x && (x.data || x.result) || null}')
                if initial and playinfo: break
            except Exception: pass
            page.wait_for_timeout(800)
        if playinfo:
            for v in (playinfo.get('dash') or {}).get('video') or []:
                u=v.get('baseUrl') or v.get('base_url')
                if u: urls.append(u)
        browser.close()
    if initial and initial.get('title'):
        owner=initial.get('owner') or {};stat=initial.get('stat') or {}
        timestamp=initial.get('pubdate')
        metadata={'bvid':bvid,'title':initial.get('title'),'description':initial.get('desc'),'published_unix':timestamp,'published_beijing':datetime.datetime.fromtimestamp(timestamp,datetime.timezone(datetime.timedelta(hours=8))).isoformat() if isinstance(timestamp,(int,float)) else None,'up_name':owner.get('name'),'up_mid':owner.get('mid'),'duration_seconds':initial.get('duration'),'cover_url':initial.get('pic'),'views':stat.get('view'),'likes':stat.get('like'),'source':'browser_initial_state'}
        (out/'video-metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
        report['metadata_complete']=True
    report['video_url_obtained']=bool(urls)
    if urls:
        headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.bilibili.com/'}
        def part(start,end):
            req=urllib.request.Request(urls[0],headers={**headers,'Range':f'bytes={start}-{end}'})
            with urllib.request.urlopen(req,timeout=30) as r:
                body=r.read();cr=r.headers.get('Content-Range','')
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',cr)
                if r.status!=206 or not m or int(m[1])!=start or int(m[2])!=end or len(body)!=end-start+1: raise RuntimeError('RANGE_INVALID')
                return body,int(m[3])
        first,total=part(0,1023)
        if total>100_000_000: raise RuntimeError('VIDEO_OVER_100MB_TEST_LIMIT')
        with (out/'video-only.m4s').open('wb') as f:
            f.write(first);pos=1024
            while pos<total:
                end=min(pos+512*1024-1,total-1)
                for attempt in range(3):
                    try: body,_=part(pos,end);break
                    except Exception:
                        if attempt==2: raise
                        time.sleep(attempt+1)
                f.write(body);pos=end+1
        report.update({'video_total_bytes':total,'video_downloaded_bytes':(out/'video-only.m4s').stat().st_size,'video_complete':(out/'video-only.m4s').stat().st_size==total})
    (out/'integration-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('INTEGRATION_RESULT',json.dumps(report,ensure_ascii=False))
    if not report['video_complete'] or not report['metadata_complete']: raise SystemExit(1)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('url');a.add_argument('--output',default='output');args=a.parse_args();fetch(args.url,args.output)
