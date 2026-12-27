# 信息驿站 · Info Station

面向 AI Agent 的轻量级信息中转工具：按需获取公开网络内容，整理为可阅读材料，临时保存并自动清理。

## 能力与导航

| 模块 | 状态 | 入口 |
| --- | --- | --- |
| 视频 | 已实现 L1/L2/L3 | [视频模块](modules/video/) |
| 文章 | 待研发 | [文章模块](modules/article/) |
| RSS | 未来扩展 | [RSS 模块](modules/rss/) |

[整体架构](docs/architecture/) · [项目资料](docs/) · [外部参考](docs/external-references/) · [公共基础设施](core/) · [第三方源码](third_party/) · [测试](tests/) · [历史归档](archive/)

当前视频源码已迁入 modules/video 与 core/storage；请求及工作流入口保持不变。以下保留完整视频使用说明。

## 视频阅读使用说明

给一个公开 B 站链接，先看关键帧和字幕，需要时再取完整视频。只处理有权使用的公开内容。

默认读取 B 站已有字幕，不做语音转录。手动增强模式可另选语音转录和画面文字识别。

公开仓库的提交历史、任务输入和运行日志可能公开可见。请勿提交私人链接、带访问凭据的地址、Cookie 或密钥。删除运行产物不会清除提交历史。

### 发起任务

1. 打开 [Video Fetcher](https://github.com/longwofeng/info-station/actions/workflows/video-fetcher.yml)，选择 **Run workflow → main**。
2. 在 **video_url** 粘贴一行手机分享文本、短链接、视频长链接或 BV 号，例如 `https://b23.tv/McdNRA1`，点击 **Run workflow**。
3. 打开本次运行，等它结束，在 **Artifacts** 下载所需压缩包。重复处理相同链接也用此入口。

具有仓库写入权限的用户或自动化程序也可以只改 [requests/video.txt](requests/video.txt)，提交到 main 自动运行。文件须为单行且内容发生变化，无需改工作流。其他公开站点仅尝试通用下载，不保证支持。

### 怎么看结果

| 产物 | 内容 | 保留 |
|---|---|---|
| review | 视频基本信息、可用封面（cover.jpg）、B 站视频在 4%、20%、40%、60%、78%、94% 的截图，取得的 SRT 和按需生成的 enhanced 目录 | 5 天 |
| fetched-video | MP4 及可用的元数据、探测报告和字幕 | 1 天 |

先读标题、封面和简介，再检查成片和探测结果，按时间看图、对照字幕。没有 SRT 不代表画面没文字；默认不做语音转写。抽样不足时再补看成片。字幕步骤允许单独失败，排查时查看该步骤日志。

### 临时存储与清理

每次正式任务启动时，清理与视频处理并行执行。清理失败不会阻断视频处理。

1. 先按创建时间清理：阅读包保留 5 天，完整视频包和其他运行产物（含测试产物）保留 24 小时。正式两类产物同时设置 GitHub 原生到期时间；其他产物的主动清理依赖下一次正式运行。
2. 若剩余占用达到 400 MiB（自设 500 MiB 预算的 80%，并非 GitHub 官方限额），按其他产物、完整视频包、阅读包的顺序，同类从旧到新删除，目标释放当时占用的 40%。本次运行的产物不参与删除。

容量清理可能让文件提前失效。需要留存的内容请及时下载。

### 助手如何按需阅读

用户仍只分享链接。助手根据聊天需要选一条路径，已有材料够用就停。驿站不自动判断笑点或调用大模型。以下请求由有写入权限的助手单独提交到 main，文件相同可换 request_id。

| 需要 | 入口与结果 |
| --- | --- |
| L1 快速浏览 | requests/video.txt 写入一行公开链接。先看标题、封面、简介，再按需看原生字幕和六帧。 |
| L2 浏览全片 | requests/review.json 写入 `{"url":"https://b23.tv/3J33Pxk","level":"L2"}`。先读 review 中 enhanced/index.json，按 segments 找到对应分钟的 JSON 和拼图。 |
| L3 复看局部 | 同一 JSON 入口，例 `{"url":"https://b23.tv/3J33Pxk","level":"L3","start":83,"seconds":8,"fps":2,"grid":"2x2","ocr":true}`。省略 level 兼容原有 L3。 |

- 二次阅读可在 JSON 加 `"reuse_run":52015708116`，换成同一视频仍有效的正式运行号。匹配主分支、工作流和 BV 才复用视频及已有原生字幕。过期或不匹配则重新获取。若同时有旧 review 且层级与区间相同，复用已请求的语音轨，采样率也相同时复用 OCR。也可直接读取旧 review 已有的文字与图片，避免重复发任务。
- L2 从头检查整个视频，忽略 start 和 seconds。默认每秒检查两次，fps 可提高检查频率。L2/L3 均支持独立开启 ocr 或 speech，默认关闭。无声硬字幕用 OCR，有语音却无原生字幕可用 speech。长视频全片识别较慢，可只对疑点做 L3。
- 时间单位为秒，格子 cell 从 0 开始按行排列。跨分钟事件在两段均可见，拼图可跨段。OCR 时间是采样窗口，语音是约 12 秒的粗窗口。缺少轨道不代表视频没有信息。索引支持解压后按段阅读，下载 GitHub 产物仍需传输整个压缩包。
- 增强失败时先检查已上传的普通包和工作流日志。B 站匿名请求可能拿不到原生字幕。当前下载上限为每条流 100 MB，工作流仍有 20 分钟时限。分享与复看请求均公开。

### 局部复看参数

单独提交 [requests/review.json](requests/review.json) 即可触发公开 B 站片段复看（请勿放入凭据；相同参数重跑可加 request_id）。也可手动 Run workflow 输入原 B 站链接。grid 默认 off；概览选 auto（按解码画面列×行：横屏 2×4、竖屏 4×2、近方形 3×3；文件 ≥50 MiB 或预计超过 90 帧分别改用 3×5、5×3、4×4；宽高比在 1/1.2 至 1.2 之间视为近方形）。画面理解有偏差时可选 2x3 或 2x2（列×行），例如 start=30、seconds=6、fps=5。支持每秒 0.5、1、2、3、5、10 帧，整数秒起点、1–360 秒且最多 360 帧。长视频分段处理。可独立勾选 OCR、speech，均需先开启 grid。review 内 enhanced 目录包含分镜、时间索引和可用的独立文字轨。转录为约 12 秒分段，并非逐句时间。缺少增强文件请查日志。

### 索引

[R02 实测和局限](docs/V2_PROGRESS.md) · [增强阅读架构与实现](docs/ENHANCED_READING.md) · 语音转录、连续抽帧、分镜拼图与画面文字识别

[正式工作流](.github/workflows/video-fetcher.yml) · [链接解析](modules/video/providers/bilibili/bilibili_share_resolve.py) · [处理脚本](modules/video/) · [故障速查与历史记录](docs/HISTORY.md) · [MIT 许可](LICENSE)

### 公众号文章阅读

提交 `requests/article.json`，例如 `{"url":"https://mp.weixin.qq.com/s/...","images":true}`，触发 [Article Fetcher](https://github.com/longwofeng/info-station/actions/workflows/article-fetcher.yml)。读取临时 article-review 产物；images 默认 false。详见[文章模块](modules/article/README.md)。
