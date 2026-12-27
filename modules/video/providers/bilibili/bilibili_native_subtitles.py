#!/usr/bin/env python3
"""Probe Bilibili's native subtitle tracks; never invokes ASR or OCR."""
import argparse
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}

def get_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.load(response)

def api(path, params):
    return get_json("https://api.bilibili.com" + path + "?" + urllib.parse.urlencode(params))

def srt_time(seconds):
    milliseconds = round(float(seconds) * 1000)
    h, rem = divmod(milliseconds, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def probe(url, output):
    match = re.search(r"BV[0-9A-Za-z]{10}", url)
    if not match:
        raise ValueError("BVID_REQUIRED")
    bvid = match.group()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    result = {"bvid": bvid, "status": "UNKNOWN", "source": "bilibili_native", "tracks": [], "asr_used": False}
    try:
        info = api("/x/web-interface/view", {"bvid": bvid})
        if info.get("code") != 0:
            raise RuntimeError("VIDEO_INFO_API_" + str(info.get("code")))
        data = info["data"]
        if data.get("bvid") != bvid:
            raise RuntimeError("BVID_MISMATCH")
        cid = data.get("cid") or (data.get("pages") or [{}])[0].get("cid")
        aid = data.get("aid")
        if not cid or not aid:
            raise RuntimeError("AID_CID_MISSING")
        result.update({"aid": aid, "cid": cid, "title": data.get("title")})
        player = api("/x/v2/dm/view", {"aid": aid, "oid": cid, "type": 1})
        result["dm_view_code"] = player.get("code")
        if player.get("code") != 0:
            result["status"] = "API_RESTRICTED"
        else:
            player_data = player.get("data") or {}
            result["need_login_subtitle"] = False
            tracks = (player_data.get("subtitle") or {}).get("subtitles") or []
            if not tracks:
                result["status"] = "LOGIN_REQUIRED" if result["need_login_subtitle"] else "NO_TRACK_EXPOSED"
            else:
                for index, track in enumerate(tracks):
                    item = {"language": track.get("lan"), "language_name": track.get("lan_doc"), "ai_type": track.get("ai_type"), "status": "UNAVAILABLE"}
                    subtitle_url = track.get("subtitle_url")
                    try:
                        if not subtitle_url:
                            raise RuntimeError("SUBTITLE_URL_MISSING")
                        if subtitle_url.startswith("//"):
                            subtitle_url = "https:" + subtitle_url
                        parsed = urllib.parse.urlparse(subtitle_url)
                        if parsed.scheme != "https" or not parsed.hostname or not (parsed.hostname == "bilibili.com" or parsed.hostname.endswith(".bilibili.com") or parsed.hostname == "bilivideo.com" or parsed.hostname.endswith(".bilivideo.com") or parsed.hostname == "hdslb.com" or parsed.hostname.endswith(".hdslb.com")):
                            raise RuntimeError("SUBTITLE_HOST_REJECTED")
                        subtitle = get_json(subtitle_url)
                        cues = []
                        for cue in subtitle.get("body", []):
                            start, end, text = cue["from"], cue["to"], cue["content"]
                            if not isinstance(text, str) or float(start) < 0 or float(end) < float(start):
                                raise ValueError("INVALID_CUE")
                            cues.append({"start": float(start), "end": float(end), "text": text})
                        if not cues:
                            raise RuntimeError("EMPTY_SUBTITLE_BODY")
                        stem = f"native-subtitle-{index:02}"
                        (output / (stem + ".json")).write_text(json.dumps({"bvid": bvid, "aid": aid, "cid": cid, "language": item["language"], "cues": cues}, ensure_ascii=False, indent=2), encoding="utf-8")
                        lines = [f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}" for i, c in enumerate(cues, 1)]
                        (output / (stem + ".srt")).write_text("\n\n".join(lines) + "\n", encoding="utf-8")
                        item.update({"status": "DOWNLOADED", "cue_count": len(cues), "json": stem + ".json", "srt": stem + ".srt"})
                    except Exception as exc:
                        item["error"] = str(exc)[:200]
                    result["tracks"].append(item)
                result["status"] = "SUCCESS" if any(t["status"] == "DOWNLOADED" for t in result["tracks"]) else "TRACK_DOWNLOAD_FAILED"
    except urllib.error.HTTPError as exc:
        result.update({"status": "HTTP_RESTRICTED", "http_status": exc.code})
    except Exception as exc:
        result.update({"status": "ERROR", "error": str(exc)[:250]})
    finally:
        (output / "native-subtitle-report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("NATIVE_SUBTITLE_RESULT", json.dumps(result, ensure_ascii=False))
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--output", default="output/subtitles")
    args = parser.parse_args()
    probe(args.url, args.output)
