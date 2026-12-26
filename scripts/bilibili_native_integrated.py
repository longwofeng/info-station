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
    from bilibili_browser_subtitles import probe
    m=re.search(r'BV[0-9A-Za-z]{10}',url)
    if not m:raise ValueError("CANONICAL_BVID_REQUIRED")
    bvid=m.group()
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    for attempt in range(3):
        probe("https://www.bilibili.com/video/"+bvid,str(out))
        if list(out.glob("subtitle-ai-*.json")):break
    observed=json.loads((out/"browser-subtitle-report.json").read_text(encoding="utf-8"))
    report={"bvid":bvid,"status":"NO_NATIVE_SUBTITLES","asr_used":False,"languages":{}}
    if observed.get("aid") is None or observed.get("cid") is None or "视频去哪了" in observed.get("page_title",""):
        report["status"]="VIDEO_IDENTITY_UNVERIFIED"
    else:
        report["aid"]=observed["aid"];report["cid"]=observed["cid"]
        for path in sorted(out.glob("subtitle-ai-*.json")):
            language=path.stem[len("subtitle-"):]
            obj=json.loads(path.read_text(encoding="utf-8"))
            body=obj.get("body")
            if not isinstance(body,list) or not body:continue
            cues=[]
            for cue in body:
                a,b=float(cue["from"]),float(cue["to"])
                if a<0 or b<=a or b>86400:raise ValueError("INVALID_TIMING")
                cues.append({"from":a,"to":b,"content":str(cue.get("content",""))})
            srt="\\n\\n".join(f"{i}\\n{stamp(c['from'])} --> {stamp(c['to'])}\\n{c['content']}" for i,c in enumerate(cues,1))
            (out/("subtitle-"+language+".srt")).write_text(srt+"\\n",encoding="utf-8")
            report["languages"][language]={"status":"DOWNLOADED","cue_count":len(cues),"sample":cues[:2]}
        if report["languages"]:report["status"]="NATIVE_SUBTITLES_DOWNLOADED"
        elif observed.get("tracks"):report["status"]="TRACKS_ONLY"
    (out/"native-subtitles-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("NATIVE_SUBTITLES_RESULT",json.dumps(report,ensure_ascii=False))
    return report

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("url");ap.add_argument("--output",default="output/subtitles");args=ap.parse_args();download(args.url,args.output)
