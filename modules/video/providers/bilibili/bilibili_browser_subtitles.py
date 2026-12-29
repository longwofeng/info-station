#!/usr/bin/env python3
"""Observe native Bilibili subtitle loading inside Playwright. No ASR or OCR."""
import json, re, argparse, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
from bilibili_protobuf_subtitles import decode_tracks, wire, rebuild_subtitle_url, diagnose_url


def protobuf_strings(data, depth=0):
    """Extract UTF-8 strings from protobuf wire fields, without a schema."""
    if depth>5: return []
    def varint(pos):
        value=0
        for n in range(10):
            if pos>=len(data): raise ValueError("TRUNCATED")
            b=data[pos];pos+=1;value|=(b&127)<<(7*n)
            if not b&128: return value,pos
        raise ValueError("VARINT_OVERFLOW")
    pos=0;found=[]
    try:
        while pos<len(data):
            tag,pos=varint(pos);wire=tag&7
            if wire==0: _,pos=varint(pos)
            elif wire==1: pos+=8
            elif wire==5: pos+=4
            elif wire==2:
                size,pos=varint(pos)
                if size>len(data)-pos: break
                chunk=data[pos:pos+size];pos+=size
                try:
                    s=chunk.decode("utf-8")
                    if s.isprintable() and len(s)>2: found.append(s[:500])
                except UnicodeDecodeError: pass
                found+=protobuf_strings(chunk,depth+1)
            else: break
    except (ValueError,IndexError): pass
    return list(dict.fromkeys(found))[:100]

def probe(url, output):
    bvid=re.search(r'BV[0-9A-Za-z]{10}',url)
    aid_match=re.search(r"/av([0-9]+)",url)
    if not bvid and not aid_match: raise ValueError("VIDEO_ID_REQUIRED")
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    result={"video_id":bvid.group() if bvid else "av"+aid_match.group(1),"status":"UNVERIFIED","asr_used":False,"responses":[],"tracks":[]}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=["--no-sandbox"])
        page=browser.new_page(locale="zh-CN")
        def on_response(response):
            u=response.url
            if not any(s in u for s in ("player/wbi/v2","player/v2","subtitle/web/view","/dm/view","aisubtitle.hdslb.com")): return
            entry={"url_path":u.split("?")[0],"http_status":response.status}
            try:
                entry["content_type"]=response.headers.get("content-type")
                body=response.body()
                entry["bytes"]=len(body)
                entry["prefix_hex"]=body[:48].hex()
                entry["sha256"]=hashlib.sha256(body).hexdigest()
                if "subtitle/web/view" in u:
                    (output/"subtitle-web-view.bin").write_bytes(body)
                    decoded=decode_tracks(body)
                    entry["protobuf_track_count"]=len(decoded)
                    entry["protobuf_languages"]=[t["language"] for t in decoded]
                    result["tracks"].extend(decoded)
                    def describe(buf,depth=0):
                        if depth>4:return []
                        try: fields=wire(buf)
                        except ValueError:return []
                        nodes=[]
                        for num,kind,v in fields[:30]:
                            n={"depth":depth,"field":num,"wire":kind}
                            if kind==2:
                                n["length"]=len(v)
                                n["head_hex"]=v[:18].hex()
                                n["children"]=describe(v,depth+1)[:15]
                            nodes.append(n)
                        return nodes
                    entry["wire_tree"]=describe(body)[:12]
                data=json.loads(body)
                entry["api_code"]=data.get("code")
                sub=(data.get("data") or {}).get("subtitle") or {}
                tracks=sub.get("subtitles") or []
                entry["track_count"]=len(tracks)
                for t in tracks:
                    result["tracks"].append({"source":entry["url_path"],"language":t.get("lan"),"url":t.get("subtitle_url")})
                if isinstance(data.get("body"),list):
                    entry["cue_count"]=len(data["body"])
                    (output/"browser-subtitle.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
            except Exception as e: entry["parse_error"]=type(e).__name__
            result["responses"].append(entry)
        page.on("response",on_response)
        try:
            nav=page.goto(url,wait_until="domcontentloaded",timeout=45000)
            result["page_status"]=nav.status if nav else None
            page.wait_for_timeout(4000)
            initial=None
            for attempt in range(6):
                try:
                    initial=page.evaluate("() => window.__INITIAL_STATE__?.videoData || null")
                    if initial: break
                except Exception:
                    pass
                page.wait_for_timeout(700)
            if initial:
                result["aid"]=initial.get("aid")
                from urllib.parse import urlsplit, parse_qs
                part=int(parse_qs(urlsplit(url).query).get("p",["1"])[0])
                selected=next((x for x in initial.get("pages",[]) if x.get("page")==part),None)
                result["cid"]=selected.get("cid") if selected else None
                result["initial_subtitle"]=initial.get("subtitle")
            # Browser-context request: same origin/referrer as player, no credentials.
            if initial:
                try:
                    apiurl="https://api.bilibili.com/x/v2/subtitle/web/view?aid="+str(initial["aid"])+"&cid="+str(result["cid"])+"&type=1"
                    res=page.request.get(apiurl,headers={"Referer":"https://www.bilibili.com/video/"+bvid.group()},timeout=12000)
                    body=res.body()
                    result["manual_subtitle_probe"]={"status":res.status,"content_type":res.headers.get("content-type"),"bytes":len(body),"protobuf_strings":protobuf_strings(body)}
                except Exception as e: result["manual_subtitle_error"]=str(e)[:200]
            # Observe actual player UI, without guessing whether CC exists.
            for attempt in range(5):
                try:
                    result["subtitle_ui_candidates"]=page.locator('[class*="subtitle"],[aria-label*="字幕"],[title*="字幕"]').count()
                    break
                except Exception:
                    page.wait_for_timeout(700)
            result["subtitle_ui_candidates"]=result.get("subtitle_ui_candidates",0)
            try:
                result["subtitle_ui_elements"]=page.locator('[class*="subtitle"],[aria-label*="字幕"],[title*="字幕"]').evaluate_all("(els) => els.slice(0,8).map(e => ({tag:e.tagName,cls:String(e.className).slice(0,140),title:e.title,aria:e.getAttribute('aria-label'),text:e.innerText?.slice(0,80)}))")
            except Exception as e: result["ui_error"]=str(e)[:120]
            try:
                result["page_title"]=page.title()
            except Exception: pass
            page.wait_for_timeout(2500)
            if not result["tracks"]:
                try:
                    page.reload(wait_until="domcontentloaded",timeout=25000)
                    page.wait_for_timeout(4000)
                except Exception as e: result["retry_error"]=type(e).__name__
        except Exception as e: result["error"]=str(e)[:250]
        for t in result["tracks"][:3]:
            u=t.get("url")
            if not u:continue
            try:
                from urllib.parse import urlsplit
                final_url=rebuild_subtitle_url(u)
                t["url_rebuilt"]=bool(final_url)
                if not final_url:t["xor_diagnostic"]=diagnose_url(u)
                if not final_url or urlsplit(final_url).hostname!="aisubtitle.hdslb.com":raise ValueError("unresolved CDN URL")
                r=page.request.get(final_url,timeout=12000)
                t["fetch_status"]=r.status
                t["fetch_type"]=r.headers.get("content-type")
                b=r.body();t["fetch_bytes"]=len(b)
                try:
                    data=json.loads(b)
                    cues=data.get("body")
                    if isinstance(cues,list) and cues:
                        (output/("subtitle-"+t["language"]+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
                        t["cue_count"]=len(cues)
                        t["sample_cues"]=cues[:3]
                except (ValueError,TypeError):pass
            except Exception as e:t["fetch_error"]=str(e)[:100]
        browser.close()
    for t in result["tracks"][:3]:
        u=t.get("url")
        if not u:continue
        try:
            from urllib.parse import urlsplit
            host=urlsplit(u).hostname
            if host!="subtitle.bilibili.com":raise ValueError("unexpected subtitle host")
            pass
        except Exception as e:t["fetch_error"]=type(e).__name__
    for t in result["tracks"]:
        if "url" in t:
            t["url_present"]=bool(t.pop("url"))
    result["status"]="SUBTITLE_BODY_CAPTURED" if any(t.get("cue_count",0)>0 for t in result["tracks"]) or (output/"browser-subtitle.json").exists() else ("TRACKS_FOUND" if result["tracks"] else "NO_SUBTITLE_OBSERVED")
    (output/"browser-subtitle-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("BROWSER_SUBTITLE_RESULT",json.dumps(result,ensure_ascii=False))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("url");a.add_argument("--output",default="output/subtitles");args=a.parse_args();probe(args.url,args.output)
