# Verified native AI subtitle extraction — BV1knSMzvEic

## Canonical identity
- User-supplied canonical URL: https://www.bilibili.com/video/BV1knSMzvEic/
- Browser page title: 和Links徒步三天，拍出了影视飓风最长的一期
- Browser videoData aid=117845749012376, cid=44759060288; both match the earlier user sample.

## Cloud verification
- Run: https://github.com/longwofeng/video-fetcher/actions/runs/51986033296 (completed).
- Anonymous Playwright browser captured native protobuf subtitle tracks.
- Reconstructed the obfuscated URL to aisubtitle.hdslb.com by using player XOR mapping and normalizing HTTPS prefix.
- ai-zh HTTP 200, 1632 timed cues, JSON captured in output/subtitles/subtitle-ai-zh.json.
- ai-ja HTTP 200, 1520 timed cues, JSON captured in output/subtitles/subtitle-ai-ja.json.
- ai-en URL reconstruction not yet validated; no English body.
- No Bilibili login, cookies, ASR, or OCR.

## Verbatim first three Chinese cues
1. 00:00:00.000–00:00:02.000 这个视频和我们的常规内容注定有所不同
2. 00:00:02.000–00:00:04.640 我和links正在新西兰的新普利茅斯
3. 00:00:04.640–00:00:07.160 LINX都是第一次到南半球来对啊

## Verbatim first three Japanese cues
1. 00:00:00.000–00:00:02.000 今回の動画は、いつもの僕たちのコンテンツとは、ひと味違うものになるはずです。
2. 00:00:02.000–00:00:04.640 僕とLinksは今、ニュージーランドのニュープリマスにいます。
3. 00:00:04.640–00:00:07.160 Linksも僕も、南半球に来るのは初めてなんです。

## Notes
The first run succeeded for actual subtitle JSON, not just track metadata. The output is preserved as an Actions artifact for 3 days; signed URLs are redacted from subsequent JSON reports. English and SRT conversion are future follow-ups.

Status: TARGET_ID_VERIFIED / AI_ZH_1632_CUES_PASS / AI_JA_1520_CUES_PASS / AI_EN_PENDING.