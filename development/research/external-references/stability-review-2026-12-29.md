# 信息驿站四项稳定性改进：社区参考（2026-12-29）

起因：[主体蛋蛋轻量审查](https://github.com/longwofeng/LIN/issues/67#issuecomment-8138423799)。本记录归档候选方案，不代表缺陷已复现或修复。

| 专项 | 参考 | 采用方向 |
|---|---|---|
| 分集身份 | [yt-dlp](https://github.com/yt-dlp/yt-dlp)、[社区讨论 #16617](https://github.com/yt-dlp/yt-dlp/issues/16617)、[既有接口研究](bilibili-api.md) | BV+CID 标识素材，P 仅作顺序；旧产物身份不明则不自动复用 |
| 语音成果 | [ffprobe](https://ffmpeg.org/ffprobe.html)、[SenseVoice](https://github.com/QwenAudio/SenseVoice) | 检测音轨、识别结果及错误分别记录；其他成功产物继续交付 |
| 清理 | [upload-artifact](https://github.com/actions/upload-artifact)、[gha-remove-artifacts](https://github.com/c-hive/gha-remove-artifacts) | 继承保留期及压力策略，主动删除仅限明确归属的产物 |
| 文章触发 | [Actions workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) | 源码回归与真实获取分离，评估手动输入参数 |

继承 [yt-dlp 笔记](yt-dlp-bilibili.md)、[BiliFlow 笔记](biliflow.md)、[多模态阅读](multimodal-video-reading-2026-12-27.md)。既有 yt-dlp 云端 412 不因本次研究而解除；BiliFlow 下载源码仍未深入审查，不直接移植。CID 不证明文本轨版本永远不变，复用时仍需核对轨道来源及参数。无语音与识别异常不能仅凭空文本区分。未知产物跳过主动删除，平台自身到期机制不受此规则控制。

证据边界：本轮归档上一轮社区调查结论及公开链接，未重新核验每个上游页面或许可证，未复现四项问题。实施前核对当前源码及必要上游证据。默认不增加第三方依赖，不重写下载器，不引入额外大模型。
