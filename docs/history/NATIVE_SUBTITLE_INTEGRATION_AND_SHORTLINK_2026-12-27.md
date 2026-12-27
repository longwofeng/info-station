# Native subtitle integration and Bilibili share URL resolution

> 历史实验路径保留；当前源码位置见 [迁移映射](PATH_MIGRATION.md)。

## Integration
- `scripts/bilibili_native_integrated.py` reuses the verified Playwright native subtitle capture, validates BV/AID/CID page identity, and converts timed JSON cues to SRT.
- Official `.github/workflows/video-fetcher.yml` now includes the native subtitle step and JSON/SRT artifacts. It is dispatched manually; the full video/audio workflow was not run in this round.
- Cloud native-subtitle validation [51987334652](https://github.com/longwofeng/info-station/actions/runs/51987334652) reported `NATIVE_SUBTITLES_DOWNLOADED`, `ai-zh` 1632 timed cues. No login and no ASR.
- Subtitle availability is intermittent: bounded retry (3 attempts) is applied; some previous runs produced no tracks.

## Short link research
- Official short links use `b23.tv`, sometimes `bili22.cn` etc; follow HTTP redirects to the final canonical video page. Reference: https://github.com/bilibili-plugins/bilibili-api-collect/blob/master/docs/misc/b23tv.md
- Open-source implementations use redirect following and BV extraction: https://github.com/Vito-Li-tech/dsh-plugin-bili-share and https://github.com/KoishiMoe/litebot/blob/master/builtin/plugins/b23extract/parser.py
- Implemented `scripts/bilibili_share_resolve.py`: extract URL from mobile share text, resolve known Bilibili short domains, reject redirects outside allowlisted domains, strip tracking query and produce canonical `https://www.bilibili.com/video/BV...`. Official workflow resolves before deciding which downloader to use.
- Mock redirect/canonical/share-text tests: [51987625086](https://github.com/longwofeng/info-station/actions/runs/51987625086), 4/4 PASS.
- **Live b23.tv short link round-trip has not yet been verified**; tests use a mocked redirect and the user-supplied canonical BV URL. The full video workflow has not been executed with a short link.

## State
Native AI Chinese subtitle extraction integrated and validated in dedicated cloud workflow; short-link normalization implemented and unit-tested. Remaining real-world validation: actual live b23 short URL through full video workflow, and English subtitle URL variant.