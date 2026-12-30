# B站视频、音频、详情云端一体化实验（2026-12-26）

> 历史实验路径保留；当前源码位置见 [迁移映射](../archive/history/PATH_MIGRATION.md)。

## 结论
**集成实验 PASS（单个 B站视频）**：https://github.com/longwofeng/info-station/actions/runs/51941965018

- BV1TxSjzPEn8
- 同一次 Playwright 浏览器访问，从页面状态取得视频详情和 DASH 视频、音频地址。
- 视频轨：4,262,668 / 4,262,668 bytes。
- 音频轨：2,732,495 / 2,732,495 bytes。
- 下载方式：沿用本地验证的严格 HTTP 206 Content-Range 与 512 KiB 分段请求，GitHub 云端不依赖本地 127.0.0.1:7897 代理。
- FFmpeg：视频流 copy、音频 AAC，合成 MP4；FFprobe 验证同时有 video/audio 流。
- metadata_complete=true, video_complete=true, audio_complete=true。
- 云端主页面状态仍为 HTTP 412，不能将单个样本通过解释为 B站所有视频通用。

## 实现
- `scripts/bilibili_browser_fetch.py` 取得并下载视频、音频和元数据。
- `.github/workflows/bilibili-ytdlp-validation.yml` 验证两轨与合成。
- `.github/workflows/video-fetcher.yml` 已同步有声 MP4 合成逻辑（commit 3859e65336af650682158d77e135cb1ca87bc342）。其他平台原 yt-dlp 路线保留。

## 尚未完成
- 正式 workflow_dispatch 的独立运行验证。
- 更多视频样本、不同编码和失败回退测试。
- 对话侧自动消费音视频、语音转录和整片理解尚未实现。
