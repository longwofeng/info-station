# Bilibili subtitle open-source route review (2026-12-26)

## Purpose
Avoid assuming a Bilibili login is mandatory for every public video or caption request. No credential collection, no ASR, and no bypass of access controls are authorized by this review.

## Prior evidence
- Test av117845749012376: user-supplied screenshot shows Chinese/English/Japanese AI subtitle menu. This establishes that tracks are visible in the user's browser, not that anonymous GitHub runners can download them.
- GitHub run 51947873459: anonymous cloud browser reached a 'video not found' page for AV URL; cannot infer subtitle absence.
- Earlier BV sample: browser captured /x/v2/subtitle/web/view HTTP 200 application/octet-stream (410 bytes), while /x/player/wbi/v2 JSON subtitle list was empty.

## External implementation references
1. https://github.com/ymt200120/bili-subtitle/blob/main/docs/PROTOCOL.md — protocol notes on legacy player endpoints, /x/v2/subtitle/web/view protobuf, and some anonymous behavior; notes anonymous access is conditional and results must be identity-checked.
2. https://github.com/ccBilly-aipm/bilibili-ai-subtitle — authenticated protobuf subtitle extraction; warns empty legacy subtitle list is not proof of no tracks.
3. https://github.com/moonmoonCL/bilibili-transcript — yt-dlp plus Chrome CDP fallback; documentation explicitly says some subtitle access requires browser login.
4. https://github.com/Tan-TanZi/bili-subtitle-downloader — userscript observes player network requests and can issue requests from browser context.
5. https://github.com/yingy-buxing/bilibili-subtitle-extractor — browser extension reuses current logged-in page without copying cookies.

## Recommended implementation sequence
1. Correctly resolve AV/BV identity, confirm page title and aid/cid match target; treat error pages as failures, not missing subtitles.
2. Decode the protobuf envelope and repeated subtitle-track field of /x/v2/subtitle/web/view, validating track language, URL, and video identity.
3. Test anonymous access on a confirmed-positive sample; distinguish HTTP 200 empty data, auth restriction, and valid tracks.
4. Reuse existing browser session when legitimately available, without exporting credentials or asking user to paste cookies.
5. Only after a valid track URL is returned, download subtitle JSON and validate timestamped cues; generate SRT.
6. If authenticated access is genuinely required, report that limitation rather than bypassing it. Keep ASR disabled pending separate authorization.

## Current status
RESEARCH_COMPLETE / IMPLEMENTATION_PENDING / NO_AUTH_REQUIRED_ASSUMPTION / NO_SUBTITLE_EXTRACTED
