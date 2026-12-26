#!/usr/bin/env python3
"""Native Bilibili AI subtitle downloader. Anonymous browser; never ASR."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from bilibili_protobuf_subtitles import decode_tracks,rebuild_subtitle_url

def stamp(seconds):
    ms=round(float(seconds)*1000)
    h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def download(url,output):
    m=re.search(r'BV[0-9A-Za-z]{10}',url)
    if not m:raise ValueError("CANONICAL_BVID_REQUIRED")
    bvid=m.group()
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    report={"bvid":bvid,"status":"NO_NATIVE_SUBTITLES","asr_used":False,"languages":{}}
    responses=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        page=browser.new_page(locale="zh-CN")
        def observe(response):
            if "/x/v2/subtitle/web/view" not in response.url or response.status!=200:return
            try:
                data=response.body()
                tracks=decode_tracks(data)
                if tracks:responses.extend(tracks)
            except Exception:pass
        page.on("response",observe)
        try:
            page.goto("https://www.bilibili.com/video/"+bvid,wait_until="domcontentloaded",timeout=45000)
            page.wait_for_timeout(5000)
            state=page.evaluate("() => window.__INITIAL_STATE__?.videoData || null")
            if not state or state.get("bvid")!=bvid or not state.get("aid") or not state.get("cid"):
                raise RuntimeError("VIDEO_IDENTITY_UNVERIFIED")
            report.update({"aid":state["aid"],"cid":state["cid"],"title":state.get("title")})
            if not responses:
                page.reload(wait_until="domcontentloaded",timeout=30000)
                page.wait_for_timeout(5000)
            for t in responses:
                language=t.get("language")
                if not language or not re.fullmatch(r"[a-z]{2,4}(?:-[a-z]{2,5})?",language):continue
                if language in report["languages"]:continue
                target=rebuild_subtitle_url(t.get("url"))
                if not target or urlsplit(target).hostname!="aisubtitle.hdslb.com":
                    report["languages"][language]={"status":"URL_UNRESOLVED"};continue
                try:
                    response=page.request.get(target,timeout=20000,headers={"Referer":"https://www.bilibili.com/"})
                    if response.status!=200:raise RuntimeError("HTTP_"+str(response.status))
                    obj=response.json();body=obj.get("body")
                    if not isinstance(body,list) or not body:raise ValueError("EMPTY_CUES")
                    cues=[]
                    for cue in body:
                        a,b=float(cue["from"]),float(cue["to"])
                        if a<0 or b<=a or b>86400:raise ValueError("INVALID_TIMING")
                        cues.append({"from":a,"to":b,"content":str(cue.get("content",""))})
                    (out/("subtitle-"+language+".json")).write_text(json.dumps({"bvid":bvid,"language":language,"body":cues},ensure_ascii=False,indent=2),encoding="utf-8")
                    srt="\n\n".join(f"{i}\n{stamp(c['from'])} --> {stamp(c['to'])}\n{c['content']}" for i,c in enumerate(cues,1))
                    (out/("subtitle-"+language+".srt")).write_text(srt+"\n",encoding="utf-8")
                    report["languages"][language]={"status":"DOWNLOADED","cue_count":len(cues),"sample":cues[:2]}
                except Exception as exc:
                    report["languages"][language]={"status":"FETCH_FAILED","error":type(exc).__name__}
            if any(x["status"]=="DOWNLOADED" for x in report["languages"].values()):
                report["status"]="NATIVE_SUBTITLES_DOWNLOADED"
            elif responses:report["status"]="TRACKS_ONLY"
        except Exception as exc:
            report["status"]="FAILED";report["error"]=str(exc)[:150]
        finally:browser.close()
    (out/"native-subtitles-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("NATIVE_SUBTITLES_RESULT",json.dumps(report,ensure_ascii=False))
    return report

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("url");ap.add_argument("--output",default="output/subtitles");args=ap.parse_args();download(args.url,args.output)
