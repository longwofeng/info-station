# V2 进度

## R02 实测（2026-12-27）

[入口和选层](../../README.md) · [算法和限制](../research/ENHANCED_READING.md) · [历史参考](../research/external-references/multimodal-video-reading-2026-12-27.md)

使用已分享的两个真实 B 站视频。同一台本地环境对每片运行一次 `python modules/video/reading/compare_reading.py 视频路径 新目录`，不含下载、上传、OCR、语音、助手阅读。每格依次为保留帧、交付图片数、图片总字节、处理秒数。固定 2 fps 分最长 180 秒处理，L2 以 2 fps 检查并使用压缩拼图，尺寸与质量不同，所以差值包含编码策略的影响。耗时随环境波动。

| 视频 | 六帧 | 固定 2 fps | 自适应 |
| --- | --- | --- | --- |
| BV1J8SYzvEia，413.30 秒，主体基本静止 | 6 / 6 / 501065 / 1.04 | 827 / 56 / 58854601 / 23.12 | 49 / 4 / 2476349 / 7.63 |
| BV1HnSMzvEV8，211.53 秒，多人物切换 | 6 / 6 / 364358 / 2.23 | 424 / 32 / 17841305 / 14.00 | 73 / 5 / 1866578 / 8.57 |

本地首版静态样本保留 70 张，检查拼图发现人物背景重复，将视觉兜底从 10 秒调至 20 秒后保留 49 张。固定采样的最后不足半秒可能因分段和 FFmpeg 舍入多一张。自适应仍需两次解码，普通闲聊优先看封面、标题和六帧。

### 正式运行与回读

- [首轮](https://github.com/longwofeng/info-station/actions/runs/52020083274) 老参数 filter_script 在云端失效，工作流显示成功但只有普通包。已改用通用滤镜参数，先上传可用产物，再核对增强步骤和分段。
- [全片一](https://github.com/longwofeng/info-station/actions/runs/52020418224) 复用首轮视频，重取到 202 条原生字幕。检查 827 帧，84 个 OCR 候选产生 78 条识别，7 段，review 为 3094174 字节。六帧仅在 82.66 秒附近取样，错过 85 秒的双行字；固定和自适应都能看到这次变化。OCR 补出了原生字幕分句中不完整的重复词，也有错字。
- [全片二](https://github.com/longwofeng/info-station/actions/runs/52020431395) 真实内容为对话短剧。检查 423 帧，4 段，中文 117 条、日文 112 条，review 为 2237535 字节。六帧在开场只取约 8.46 秒，自适应保留 0、2.5、3.5、4、5 秒等人物切换和约 40.5 秒举起道具的动作。两片均校验分段中的图片、格号和时间对应关系。
- [局部复看](https://github.com/longwofeng/info-station/actions/runs/52020519569) 复用此前运行的视频与原生字幕，83–91 秒共 16 帧、4 张 2×2，3 条原生字幕、4 条 OCR、1 个语音粗窗口，review 为 3487461 字节。局部高清包比本例全片概览还大。语音有同音误识，准备及执行约 62 秒，保留为选用项。
- [合成回归](https://github.com/longwofeng/info-station/actions/runs/52020418214) 通过。无声画面 65 秒，130 个检查点，保留 7 帧，发现 22 秒与 24.5 秒的局部变化；另验跨分钟文字去重、四种拼图、英文 OCR 和中文语音样本。无声 DASH 网络下载尚未单独实测。
- [同片换布局](https://github.com/longwofeng/info-station/actions/runs/52020777331) 2×3 共 3 张，review 为 2263587 字节。日志确认复用视频、OCR、ASR，回读后两轨与前一次逐字节相同，未再次下载安装语音模型。
- [普通分享](https://github.com/longwofeng/info-station/actions/runs/52020658895) 单独提交普通链接，review 为 711176 字节，确认封面、元数据、六帧及 202 条 SRT，未触发增强。

两条实片仅供案例观察，没有逐帧人工标注或通用召回率结论。Actions 产物按原策略到期，长期记录仅留统计及运行链接。

## R02 之前的实验记录（历史状态）

[云端回归](https://github.com/longwofeng/info-station/actions/runs/52014800543)通过：合成竖屏四种布局、时间起点与页数、英文 HELLO 去重、SenseVoice 自带中文样本。手动增强入口 e1b381f 已接入，默认关闭。尚未验证正式手动入口真实视频、中文 OCR、无声和混合场景、完整成本。当前连接器无 dispatch 操作。OCR 仅合并整帧相邻相同文字；ASR 为粗分段。详见 README 和 [架构](../research/ENHANCED_READING.md)。
