#!/usr/bin/env python3
"""Anonymous, bounded Bilibili protobuf subtitle probe; never runs ASR."""
import argparse, json, urllib.parse, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright

def wire(data):
    def vint(p):
        v=0
        for n in range(10):
            if p>=len(data): raise ValueError("truncated varint")
            b=data[p];p+=1;v|=(b&127)<<(7*n)
            if not b&128:return v,p
        raise ValueError("overflow")
    p=0;out=[]
    while p<len(data):
        tag,p=vint(p);num=tag>>3;kind=tag&7
        if not num: raise ValueError("zero field")
        if kind==0: v,p=vint(p)
        elif kind==1:
            if p+8>len(data):raise ValueError("truncated fixed64")
            v=data[p:p+8];p+=8
        elif kind==5:
            if p+4>len(data):raise ValueError("truncated fixed32")
            v=data[p:p+4];p+=4
        elif kind==2:
            n,p=vint(p)
            if n>len(data)-p:raise ValueError("truncated bytes")
            v=data[p:p+n];p+=n
        else:raise ValueError("unsupported wire type")
        out.append((num,kind,v))
    return out

# XOR path reconstruction documented by Rx12453345/dsh-bilibili-pro (lib/subtitle-url.js).
# The player maps opaque subtitle.bilibili.com paths to aisubtitle.hdslb.com.
KEY_PAIRS = [
    ('nP](wOFRvU.+<fjS{jn-!$D|Dz&" ,zT\x60'.replace('" ,','",'), '=CFxYRn{.y|uVyO$uh&sikph?N.ilF/'),
    ('Bn"q~|albg@]Go~ACgyDvKnd+)_D}^&J?', "Cu~L!xs~f^&r@'vh=q]q{eeng*sEg^kp#J"),
]

def rebuild_subtitle_url(raw):
    if not raw:return None
    if raw.startswith("https://subtitle.bilibili.com/"):raw=raw[6:]
    if raw.startswith('//aisubtitle.hdslb.com/'):
        return 'https:'+raw
    if not raw.startswith('//subtitle.bilibili.com/'):
        return None
    from urllib.parse import unquote_to_bytes, quote
    path_and_query=raw[len('//subtitle.bilibili.com/'):]
    path,sep,query=path_and_query.partition('?')
    path=unquote_to_bytes(path).decode("latin-1")
    for prefix,key in KEY_PAIRS:
        key+='bilibili'
        decoded=''.join(chr(ord(ch)^ord(key[i%len(key)])) for i,ch in enumerate(path))
        if decoded.startswith(prefix):
            suffix=decoded[len(prefix):]
            if not suffix.startswith('/'):suffix='/'+suffix
            return 'https://aisubtitle.hdslb.com'+quote(suffix,safe='/._-~')+('?' +query if sep else '')
    return None

def diagnose_url(raw):
    if not raw:return []
    if raw.startswith("https://subtitle.bilibili.com/"):raw=raw[6:]
    if not raw.startswith("//subtitle.bilibili.com/"):return []
    from urllib.parse import unquote_to_bytes
    path=unquote_to_bytes(raw.split("/",3)[-1].split("?",1)[0]).decode("latin-1")
    out=[]
    for prefix,key in KEY_PAIRS:
        key+="bilibili"
        decoded="".join(chr(ord(ch)^ord(key[i%len(key)])) for i,ch in enumerate(path))
        out.append({"match":decoded.startswith(prefix),"decoded_prefix_hex":decoded[:24].encode("latin-1").hex(),"expected_prefix_hex":prefix[:24].encode("latin-1").hex()})
    return out

def decode_tracks(blob):
    """Conservative recursive discovery: language + subtitle URL must share a message."""
    found=[]
    def visit(buf,depth):
        if depth>7:return
        try: fields=wire(buf)
        except ValueError:return
        strings=[]
        for number,kind,val in fields:
            if kind!=2:continue
            try:
                s=val.decode("utf-8")
                if s.isprintable() and len(s)<4096:strings.append((number,s))
            except UnicodeDecodeError:pass
        urls=[s for _,s in strings if "subtitle.bilibili.com" in s or "aisubtitle.hdslb.com" in s]
        langs=[s for _,s in strings if s in ("ai-zh","ai-en","ai-ja","zh-CN","en","ja","zh-Hans","zh-Hant")]
        if urls and langs:
            for u in urls:
                found.append({"language":langs[0],"url":u if u.startswith("http") else "https:"+u,"message_depth":depth})
        for _,kind,val in fields:
            if kind==2 and len(val)>2:visit(val,depth+1)
    visit(blob,0)
    return list({(t["language"],t["url"]):t for t in found}.values())

def run(a):
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    report={"aid":a.aid,"cid":a.cid,"status":"UNKNOWN","asr_used":False,"attempts":[],"tracks":[]}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        page=browser.new_page(locale="zh-CN",extra_http_headers={"Referer":"https://www.bilibili.com/"})
        try:
            page.goto("https://www.bilibili.com/video/av"+str(a.aid),wait_until="domcontentloaded",timeout=35000)
        except Exception as e:report["navigation_error"]=str(e)[:180]
        for endpoint,params in [
            ("/x/v2/subtitle/web/view",{"aid":a.aid,"cid":a.cid,"type":1}),
            ("/x/v2/subtitle/web/view",{"aid":a.aid,"oid":a.cid,"type":1}),
            ("/x/v2/subtitle/web/view",{"aid":a.aid,"cid":a.cid}),
            ("/x/player/wbi/v2",{"aid":a.aid,"cid":a.cid})
        ]:
            url="https://api.bilibili.com"+endpoint+"?"+urllib.parse.urlencode(params)
            entry={"endpoint":endpoint,"params":list(params),"status":None}
            try:
                resp=page.request.get(url,timeout=15000)
                body=resp.body()
                entry.update({"status":resp.status,"bytes":len(body),"type":resp.headers.get("content-type"),"sha256":hashlib.sha256(body).hexdigest()})
                if "subtitle/web/view" in endpoint and resp.status==200:
                    tracks=decode_tracks(body)
                    entry["decoded_track_count"]=len(tracks)
                    entry["wire_fields"]=[{"field":n,"wire":k,"size":len(v) if isinstance(v,bytes) else None} for n,k,v in wire(body)][:20]
                    report["tracks"]+=tracks
                elif "player/wbi" in endpoint:
                    data=resp.json();entry["api_code"]=data.get("code")
                    sub=(data.get("data") or {}).get("subtitle") or {}
                    entry["legacy_track_count"]=len(sub.get("subtitles") or [])
            except Exception as e:entry["error"]=str(e)[:180]
            report["attempts"].append(entry)
        for index,t in enumerate(report["tracks"]):
            try:
                parsed=urllib.parse.urlsplit(t["url"])
                if parsed.scheme!="https" or not (parsed.hostname=="subtitle.bilibili.com" or parsed.hostname=="aisubtitle.hdslb.com"):raise ValueError("untrusted host")
                resp=page.request.get(t["url"],timeout=15000)
                data=resp.json()
                cues=data.get("body")
                if not isinstance(cues,list) or not cues:raise ValueError("no cues")
                cleaned=[]
                for cue in cues:
                    start,end=float(cue["from"]),float(cue["to"])
                    if start<0 or end<=start:continue
                    cleaned.append({"start":start,"end":end,"text":str(cue.get("content",""))})
                if not cleaned:raise ValueError("no valid cues")
                stem=f"protobuf-subtitle-{index:02}"
                (out/(stem+".json")).write_text(json.dumps(cleaned,ensure_ascii=False,indent=2),encoding="utf-8")
                def stamp(t):
                    ms=round(t*1000);h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);s,ms=divmod(ms,1000)
                    return f"{h:02}:{m:02}:{s:02},{ms:03}"
                srt="\n\n".join(f"{i}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}" for i,c in enumerate(cleaned,1))
                (out/(stem+".srt")).write_text(srt+"\n",encoding="utf-8")
                t["cue_count"]=len(cleaned);t["status"]="DOWNLOADED"
            except Exception as e:t["status"]="DOWNLOAD_FAILED";t["error"]=str(e)[:180]
        browser.close()
    report["status"]="SUCCESS" if any(t.get("status")=="DOWNLOADED" for t in report["tracks"]) else ("TRACKS_FOUND" if report["tracks"] else "NO_TRACKS_DECODED")
    (out/"protobuf-subtitle-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PROTOBUF_SUBTITLE_RESULT",json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--aid",type=int,default=117845749012376);p.add_argument("--cid",type=int,default=44759060288);p.add_argument("--output",default="output/subtitles");run(p.parse_args())
