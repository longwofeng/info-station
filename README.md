# 视频驿站

给一个公开 B 站链接，先看关键帧和字幕，需要时再取完整视频。只使用获准公开的内容，输入和提交历史公开，不要填写私人链接、Cookie 或密钥。

## 发起任务

1. 打开 [Video Fetcher](https://github.com/longwofeng/video-fetcher/actions/workflows/video-fetcher.yml)，选择 **Run workflow → main**。
2. 在 **video_url** 粘贴一行手机分享文本、短链接、视频长链接或 BV 号，例如 `https://b23.tv/McdNRA1`，点击 **Run workflow**。
3. 打开本次运行，等它结束，在 **Artifacts** 下载所需压缩包。重复处理相同链接也用此入口。

有写权限的助手也可以只改 [requests/video.txt](requests/video.txt)，提交到 main 自动运行。文件须为单行且内容发生变化，无需改工作流。其他公开站点仅尝试通用下载，不保证支持。

## 怎么看结果

| 产物 | 内容 | 保留 |
|---|---|---|
| review | 视频基本信息、可用封面（cover.jpg）、B 站视频在 4%、20%、40%、60%、78%、94% 的截图，以及取得的 SRT | 1 天 |
| fetched-video | MP4 及可用的元数据、探测报告和字幕 | 7 天 |

先读标题、封面和简介，再检查成片和探测结果，按时间看图、对照字幕。没有 SRT 不代表画面没文字；不做语音转写。抽样不足时再补看成片。字幕步骤允许单独失败，排查时查看该步骤日志。

## 索引

[正式工作流](.github/workflows/video-fetcher.yml) · [链接解析](scripts/bilibili_share_resolve.py) · [处理脚本](scripts/) · [故障速查与历史记录](docs/HISTORY.md) · [MIT 许可](LICENSE)
