#!/usr/bin/env python3
"""Bilibili browser-based DASH video/audio fetch plus metadata, single browser visit."""
import argparse, datetime, json, os, re, time, urllib.request
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

def fetch(url, out):
    match=re.search(r'BV[0-9A-Za-z]{10}',url)
    if not match: raise ValueError('BVID_REQUIRED')
    bvid=match.group(0)
    part=int(parse_qs(urlparse(url).query).get('p',['1'])[0])
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    report={'bvid':bvid,'video_complete':False,'metadata_complete':False,'audio_downloaded':False,'audio_complete':False}
    urls=[];audio_urls=[]; observed=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
        page=browser.new_page(locale='zh-CN')
        def response(r):
            try:
                if 'playurl' in urlparse(r.url).path and r.status==200:
                    data=r.json().get('data') or {}
                    response_cid=parse_qs(urlparse(r.url).query).get('cid',[''])[0]
                    observed.append((response_cid,data))

            except Exception: pass
        page.on('response',response)
        response=page.goto(url,wait_until='domcontentloaded',timeout=45000)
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
        selected=next((x for x in (initial or {}).get('pages',[]) if x.get('page')==part),None)
        if not selected or not selected.get('cid'): raise ValueError('PART_IDENTITY_UNVERIFIED')
        matching=[data for observed_cid,data in observed if observed_cid==str(selected['cid'])]
        if matching: playinfo=matching[-1]
        elif str((initial or {}).get('cid'))!=str(selected['cid']):
            endpoint='https://api.bilibili.com/x/player/playurl'
            res=page.request.get(endpoint,params={'bvid':bvid,'cid':str(selected['cid']),'qn':'64','fnval':'4048','fourk':'0'},headers={'Referer':url,'User-Agent':'Mozilla/5.0'},timeout=15000)
            payload=res.json()
            playinfo=payload.get('data') or {}
            if payload.get('code')!=0 or not (playinfo.get('dash') or {}).get('video'):
                raise ValueError('PART_PLAYURL_FAILED: '+str(payload.get('code'))+' '+str(payload.get('message')))
        if playinfo:
            for a in (playinfo.get('dash') or {}).get('audio') or []:
                u=a.get('baseUrl') or a.get('base_url')
                if u: audio_urls.append(u)
            for v in (playinfo.get('dash') or {}).get('video') or []:
                u=v.get('baseUrl') or v.get('base_url')
                if u: urls.append(u)
        browser.close()
    pages=(initial or {}).get('pages') or []
    selected=next((x for x in pages if x.get('page')==part),None)
    if not selected or not selected.get('cid'): raise ValueError('PART_IDENTITY_UNVERIFIED')
    cid=selected['cid']
    if initial and initial.get('title'):
        owner=initial.get('owner') or {};stat=initial.get('stat') or {}
        timestamp=initial.get('pubdate')
        metadata={'bvid':bvid,'cid':cid,'page':part,'title':initial.get('title'),'description':initial.get('desc'),'published_unix':timestamp,'published_beijing':datetime.datetime.fromtimestamp(timestamp,datetime.timezone(datetime.timedelta(hours=8))).isoformat() if isinstance(timestamp,(int,float)) else None,'up_name':owner.get('name'),'up_mid':owner.get('mid'),'duration_seconds':selected.get('duration'),'cover_url':initial.get('pic'),'views':stat.get('view'),'likes':stat.get('like'),'source':'browser_initial_state'}
        (out/'video-metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
        report['metadata_complete']=True
    report['video_url_obtained']=bool(urls)
    report['audio_url_obtained']=bool(audio_urls)
    headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.bilibili.com/'}
    def download_track(candidates,name):
        if not candidates: return None
        def part(url,start,end):
            req=urllib.request.Request(url,headers={**headers,'Range':f'bytes={start}-{end}'})
            with urllib.request.urlopen(req,timeout=30) as r:
                body=r.read();cr=r.headers.get('Content-Range','')
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',cr)
                if r.status!=206 or not m or int(m[1])!=start or int(m[2])!=end or len(body)!=end-start+1: raise RuntimeError('RANGE_INVALID')
                return body,int(m[3])
        last=None
        for candidate in list(dict.fromkeys(candidates)):
            try:
                first,total=part(candidate,0,1023)
                if total>100_000_000: raise RuntimeError('TRACK_OVER_100MB_TEST_LIMIT')
                with (out/name).open('wb') as f:
                    f.write(first);pos=1024
                    while pos<total:
                        end=min(pos+512*1024-1,total-1)
                        for attempt in range(3):
                            try: body,_=part(candidate,pos,end);break
                            except Exception:
                                if attempt==2: raise
                                time.sleep(attempt+1)
                        f.write(body);pos=end+1
                return total
            except Exception as e:
                last=e
                (out/name).unlink(missing_ok=True)
        raise RuntimeError(f'{name} download failed: {type(last).__name__}')
    if urls:
        total=download_track(urls,'video-only.m4s')
        report.update({'video_total_bytes':total,'video_downloaded_bytes':(out/'video-only.m4s').stat().st_size,'video_complete':(out/'video-only.m4s').stat().st_size==total})
    if audio_urls:
        total=download_track(audio_urls,'audio-only.m4s')
        report.update({'audio_total_bytes':total,'audio_downloaded_bytes':(out/'audio-only.m4s').stat().st_size,'audio_complete':(out/'audio-only.m4s').stat().st_size==total,'audio_downloaded':True})
    (out/'integration-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('INTEGRATION_RESULT',json.dumps(report,ensure_ascii=False))
    if not report['video_complete'] or not report['metadata_complete'] or (audio_urls and not report['audio_complete']): raise SystemExit(1)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('url');a.add_argument('--output',default='output');args=a.parse_args();fetch(args.url,args.output)
