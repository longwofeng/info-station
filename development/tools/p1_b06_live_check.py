"""Exercise the real Bilibili review artifact through gateway operations and verify a real reused frame artifact."""
import argparse
import base64
import hashlib
import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path
from unittest.mock import patch


def read_json(z, name):
    return json.loads(z.read(name).decode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-zip", required=True)
    parser.add_argument("--frame-dir", required=True)
    parser.add_argument("--source-run", required=True)
    parser.add_argument("--review-artifact", required=True)
    parser.add_argument("--frame-run", required=True)
    parser.add_argument("--frame-time", type=float, default=83.42)
    parser.add_argument("--output", default="p1-b06-report.json")
    args = parser.parse_args()

    review_bytes = Path(args.review_zip).read_bytes()
    review_sha = hashlib.sha256(review_bytes).hexdigest()
    with zipfile.ZipFile(io.BytesIO(review_bytes)) as archive:
        assert archive.testzip() is None, "source review ZIP CRC failure"
        infos = [x for x in archive.infolist() if not x.is_dir()]
        names = {x.filename for x in infos}
        assert "video-metadata.json" in names
        metadata = read_json(archive, "video-metadata.json")
        bvid, cid = metadata.get("bvid"), metadata.get("cid")
        assert bvid and cid, "source review metadata lacks BVID/CID"
        assert "frames/04.jpg" in names and "cover.jpg" in names
        subtitle_path = "subtitles/subtitle-ai-zh.srt"
        assert subtitle_path in names, "native subtitle artifact missing"
        subtitle_text = archive.read(subtitle_path).decode("utf-8")
        assert len(subtitle_text.strip()) > 100, "subtitle artifact unexpectedly empty"
        assert len([x for x in names if x.startswith("frames/") and x.lower().endswith(".jpg")]) >= 6

    # Import the production gateway implementation with an isolated dummy credential.
    os.environ["STATION_KEYS"] = "B06_INTEGRATION_ONLY_DUMMY_KEY_0123456789"
    os.environ["GH_TOKEN"] = os.environ.get("GH_TOKEN", "b06-non-secret-test-token")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gateway"))
    import server

    owner = "b06-owner-primary"
    task = "p1-b06-source-task"
    artifact_id = str(args.review_artifact)
    spec = json.dumps({"url": "https://www.bilibili.com/video/" + bvid, "level": "L1"}, sort_keys=True)
    server.db.execute("insert or replace into tasks values(?,?,?,?,?)",
                      (task, owner, spec, time.time(), int(args.source_run)))
    server.db.commit()
    calls = []

    def fake_gh(path, data=None, binary=False):
        assert path == "artifacts/" + artifact_id + "/zip", path
        assert binary is True
        calls.append(path)
        return io.BytesIO(review_bytes)

    event = {}
    token = server._usage.set(event)
    try:
        with patch.object(server, "resolve", side_effect=lambda row: {
            "task": task, "status": "success", "run": int(args.source_run),
            "workflow_conclusion": "success",
            "artifacts": {"review": int(args.review_artifact)},
            "artifact_state": "available",
        }), patch.object(server, "gh", side_effect=fake_gh):
            overview = server.execute(owner, "overview", {"task": task})
            listing = server.execute(owner, "list", {"task": task})
            subtitle = server.execute(owner, "read", {"task": task, "file": subtitle_path})
            preview = server.execute(owner, "image", {"task": task, "file": "frames/04.jpg", "mode": "preview"})
            tile = server.execute(owner, "image", {"task": task, "file": "frames/04.jpg", "mode": "tile", "x": 0, "y": 0, "size": 128})
            original = server.execute(owner, "image", {"task": task, "file": "frames/04.jpg", "mode": "original"})
            raw = server.execute(owner, "read", {"task": task, "file": "frames/04.jpg"}, raw=lambda z, path: z.read(path))
    finally:
        server._usage.reset(token)

    assert "video-metadata.json" in overview["text"]
    assert len(overview["pictures"]) >= 2
    listed = {x["file"] for x in listing["files"]}
    assert {"frames/04.jpg", "cover.jpg", subtitle_path} <= listed
    decoded_subtitle = base64.b64decode(subtitle["data"]).decode("utf-8")
    assert len(decoded_subtitle.strip()) > 100
    assert preview["lossy"] is True and preview["pictures"][0]["mime"] == "image/jpeg"
    tile_bytes = base64.b64decode(tile["pictures"][0]["data"])
    assert tile["width"] == 128 and tile["height"] == 128 and tile_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    original_bytes = base64.b64decode(original["pictures"][0]["data"])
    assert original_bytes == raw == zipfile.ZipFile(io.BytesIO(review_bytes)).read("frames/04.jpg")
    assert len(calls) == 1, "same-owner sequential operations downloaded the same ZIP more than once"
    assert event.get("artifact_zip_downloads") == 1
    assert event.get("artifact_zip_download_bytes") == len(review_bytes)
    assert event.get("artifact_cache_hits") == 6
    assert event.get("artifact_cache_entries") == 1
    assert event.get("artifact_cache_bytes") == len(review_bytes)

    # A second owner must not inherit the first owner's cache entry.
    owner2_event = {}
    token = server._usage.set(owner2_event)
    try:
        with patch.object(server, "gh", side_effect=fake_gh):
            with server.cached_artifact("b06-owner-secondary", args.source_run, artifact_id) as cached:
                with zipfile.ZipFile(cached) as archive:
                    assert archive.testzip() is None
                    assert archive.read(subtitle_path) == zipfile.ZipFile(io.BytesIO(review_bytes)).read(subtitle_path)
    finally:
        server._usage.reset(token)
    assert len(calls) == 2
    assert owner2_event.get("artifact_cache_misses") == 1
    assert owner2_event.get("artifact_zip_downloads") == 1
    assert owner2_event.get("artifact_cache_hits", 0) == 0

    frame_root = Path(args.frame_dir)
    frame_meta_path = frame_root / "frames" / "frame.json"
    frame_path = frame_root / "frames" / "frame.png"
    stats_path = frame_root / "reuse-stats.json"
    assert frame_meta_path.is_file() and frame_path.is_file() and stats_path.is_file()
    frame_meta = json.loads(frame_meta_path.read_text(encoding="utf-8"))
    reuse_stats = json.loads(stats_path.read_text(encoding="utf-8"))
    assert reuse_stats.get("schema") == 1
    assert reuse_stats.get("video_reused") is True, "frame run did not confirm source-video reuse"
    assert reuse_stats.get("frame_extraction_succeeded") is True
    assert abs(float(frame_meta["requested_time"]) - args.frame_time) < 0.001
    assert float(frame_meta["actual_time"]) + 1e-6 >= args.frame_time
    assert float(frame_meta["actual_time"]) < float(metadata.get("duration_seconds", 0))
    assert frame_meta["source_width"] == frame_meta["width"]
    assert frame_meta["source_height"] == frame_meta["height"]
    assert frame_path.stat().st_size > 0
    from PIL import Image
    with Image.open(frame_path) as image:
        image.verify()
    with Image.open(frame_path) as image:
        assert image.size == (frame_meta["source_width"], frame_meta["source_height"])
    assert not (frame_root / "video.mp4").exists(), "frame-only Artifact unexpectedly re-uploaded source video"

    report = {
        "status": "PASS",
        "source": {
            "run_id": int(args.source_run), "branch": "main",
            "workflow": ".github/workflows/video-fetcher.yml",
            "bvid": bvid, "cid": cid, "title": metadata.get("title"),
            "duration_seconds": metadata.get("duration_seconds"),
            "review_artifact_id": int(args.review_artifact),
            "review_zip_bytes": len(review_bytes), "review_zip_sha256": review_sha,
            "review_file_count": len(infos), "subtitle_bytes": len(subtitle_text.encode("utf-8")),
        },
        "real_gateway_operations": {
            "overview": "PASS", "list": "PASS", "read_subtitle": "PASS",
            "image_preview": "PASS", "image_tile": "PASS",
            "image_original": "PASS", "raw_original_bytes": "PASS",
        },
        "cache_accounting": {
            "primary_owner_downloads": event["artifact_zip_downloads"],
            "primary_owner_download_bytes": event["artifact_zip_download_bytes"],
            "primary_owner_cache_hits": event["artifact_cache_hits"],
            "primary_owner_cache_entries": event["artifact_cache_entries"],
            "primary_owner_cache_bytes": event["artifact_cache_bytes"],
            "secondary_owner_downloads": owner2_event["artifact_zip_downloads"],
            "secondary_owner_cache_hits": owner2_event.get("artifact_cache_hits", 0),
            "owner_isolation": "PASS",
        },
        "frame": {
            "run_id": int(args.frame_run), "branch": "default-test",
            "requested_time": frame_meta["requested_time"],
            "actual_time": frame_meta["actual_time"],
            "source_resolution": [frame_meta["source_width"], frame_meta["source_height"]],
            "output_resolution": [frame_meta["width"], frame_meta["height"]],
            "png_bytes": frame_path.stat().st_size,
            "video_reused": reuse_stats["video_reused"],
            "frame_extraction_succeeded": reuse_stats["frame_extraction_succeeded"],
        },
    }
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
