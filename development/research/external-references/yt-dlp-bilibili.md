# yt-dlp：B站下载实现审查

- 上游：https://github.com/yt-dlp/yt-dlp
- 核查源码：https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/bilibili.py
- 核查日期：2026-12-26（查看当时 master，非固定版本）
- 证据级别：**源码已核对；云端执行未成功**。

## 源码中实际看到的处理
- `BilibiliBaseIE` 设置 `Referer: https://www.bilibili.com/`。
- 明确注释部分 B站 CDN 拒绝不带 Range 或开放结尾的 Range 请求，并设置 `http_chunk_size = 10 << 20`（10 MiB，分段读取）。
- `extract_formats` 从播放信息中分别取音频、视频地址，兼容 `baseUrl/base_url`。
- `_download_playinfo` 调用 `/x/player/wbi/playurl`，带签名参数及播放器相关参数。由此可见它不是单纯拿一个视频编号直接下载文件。

## 与本仓库实验的关系
- 已试过的 GitHub Actions：yt-dlp 2026.12.12 候选在网页提取阶段返回 HTTP 412，**尚未走到分段下载**。
- 另一个自写 DASH 下载候选能取到播放信息，但 CDN 分段请求返回 HTTP 403。
- 因此「上游支持分段」不等于「本仓库云端已经成功」。

## 后续优先复用的方向
1. 先比较上游网页提取和已成功的接口查询路径，避免重复写下载器。
2. 确认网页 412 的具体环节，再检查媒体 CDN 403。
3. 固定测试视频、软件版本和网络条件后做云端对照；避免混淆本地 500 秒视频与云端另一视频。

## 注意
上述源码为核查当时的 master，后续更新可能改变行为；重新使用前检查对应发布版本。不要在公开日志记录 Cookie、签名媒体地址或密钥。
