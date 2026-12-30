# Native Bilibili AI subtitles — protobuf validation, 2026-12-26

> 历史实验路径保留；当前源码位置见 [迁移映射](PATH_MIGRATION.md)。

## Scope
Confirmed-positive user sample: av117845749012376, cid 44759060288. Anonymous GitHub Actions; no ASR, no cookies, no login.

## Reproducible evidence
- [Run 51948569155](https://github.com/longwofeng/info-station/actions/runs/51948569155): a *manual* API call with aid+oid returned a 40-byte protobuf without tracks; the legacy JSON API returned zero tracks. This did not prove absence.
- [Run 51948690442](https://github.com/longwofeng/info-station/actions/runs/51948690442): **browser-captured** /x/v2/subtitle/web/view HTTP 200, application/octet-stream, 3046 bytes; recursive protobuf wire parsing found **three AI tracks: ai-zh, ai-en, ai-ja**. Legacy /x/player/wbi/v2 still returned zero tracks. This establishes that anonymous browser-context observation can expose subtitle track metadata without supplying a Bilibili login.
- The page itself displayed a video-not-found page in cloud; the observed response still contained tracks, and the video identity must be verified before claiming subtitle-body success.
- The returned subtitle URL fields contain nonprintable/binary content when naively decoded; no valid timestamped cue JSON or SRT has been produced. **TRACKS_FOUND is not SUBTITLE_DOWNLOADED**.

## Changes
- scripts/bilibili_protobuf_subtitles.py: bounded generic protobuf wire decoder, tracks discovery, JSON/SRT output only on valid cue response.
- scripts/bilibili_browser_subtitles.py: decode **actual player network response**, not an unrelated follow-up request.
- Workflow exercises the confirmed-positive AV sample and retains evidence.
- Signed subtitle URLs redacted from subsequent reports/logs in f3b98d8; earlier run logs may contain expiring signed URLs.

## Next implementation gap
Decode subtitle URL wire fields according to the actual schema/encoding (not naive UTF-8 string scanning), validate target aid/cid, then fetch and validate timed cues. If access is denied, report the exact permission failure. Avoid credentials or ASR until necessary and explicitly authorized.

Status: ANONYMOUS_PROTOBUF_TRACKS_FOUND / THREE_LANGUAGES / SUBTITLE_BODY_NOT_EXTRACTED.
