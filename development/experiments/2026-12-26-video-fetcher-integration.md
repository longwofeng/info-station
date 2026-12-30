# 视频获取 + 视频详情一体化工程（2026-12-26）

> 历史实验路径保留；当前源码位置见 [迁移映射](../archive/history/PATH_MIGRATION.md)。

## 验证
- 集成候选运行：https://github.com/longwofeng/info-station/actions/runs/51941550229
- 同一次 Playwright 浏览器会话取得视频详情与 DASH 视频轨道地址，下载完整视频轨道。
- 结果：metadata_complete=true, video_complete=true；4,262,668 / 4,262,668 bytes；FFprobe 验证仅视频流。
- 视频：BV1TxSjzPEn8；页面主请求仍 HTTP 412。
- 无音频、无合成原始音视频轨道。

## 工程交付
- 脚本：scripts/bilibili_browser_fetch.py（commit a924f307005acc3fad6adb846b80d31ea10b98b4）
- 集成候选：.github/workflows/bilibili-ytdlp-validation.yml（commit 2152fe0b33a6822ba031cfd5e5bc22a0a77822b7）
- 正式工作流：.github/workflows/video-fetcher.yml（commit 61bba32a291349ad25faaeeb889ce1deb8d90edb）
- 正式工作流中 B站链接走浏览器脚本，输出 video.mp4（仅视频，无音频）、video-metadata.json、integration-report.json；其他平台保留原 yt-dlp 路径。

## 尚未验证
- **正式 workflow_dispatch 入口尚未完成独立实际运行验证**，不能宣称正式产品发布通过。
- B站当前只支持标准含 BV 号的 bilibili.com/video/ URL；短链接和其他域名不在此轮范围。
- B站音频与有声 MP4 尚未接入；本轮 video.mp4 是无声画面。
- 单一公开视频通过，不代表跨视频稳定性。
