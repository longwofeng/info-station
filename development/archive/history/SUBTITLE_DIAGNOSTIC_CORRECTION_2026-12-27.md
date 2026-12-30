# Subtitle diagnostic correction — 2026-12-27

## Identity warning
The cloud AV URL renders a video-not-found page. Captured protobuf track IDs start with 218..., whereas the user-supplied sample aid is 117845749012376 and cid 44759060288. These tracks cannot be attributed to the target video. Earlier positive-sample attribution was overstated.

## Root causes
- subtitle.bilibili.com is an obfuscated placeholder host; player XOR-decodes its path and rewrites to aisubtitle.hdslb.com. Source: https://github.com/Rx12453345/dsh-bilibili-pro/blob/main/lib/subtitle-url.js
- The observed DNS ENOTFOUND is not proof of a login requirement.
- Protobuf field 3 is language, field 5 is encoded URL; naive UTF-8 path handling loses bytes.
- A reconstruction implementation and bounded retries were tested, but no valid target transcript was obtained.
- Runs 51974350041, 51976062742, 51976254625 were inspected; no verified subtitle body.
- https://github.com/ymt200120/bili-subtitle/blob/main/docs/PROTOCOL.md documents anonymous dm/view subtitle metadata and correct oid=cid, pid=aid parameters.

## Blocker
Need canonical BV URL or authoritative video identity mapping. Confirm aid/cid before attributing tracks or showing captions. No ASR, no credentials.

Status: NO_VERIFIED_TARGET_TRACK / NO_SUBTITLE_BODY / CANONICAL_VIDEO_ID_NEEDED.