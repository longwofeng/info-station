# 视频驿站建立前的早期工具调查（追溯整理）

整理日期：2026-12-26。来源为早期对话记录回溯与部分公开仓库核对；**不是对所有项目的重新完整源码审计**。

| 项目 | 当时关注的能力 | 公开入口 | 当前证据状态 |
| --- | --- | --- | --- |
| github-action-tasks | 让 GitHub Actions 执行任务；早期讨论过 Issue JSON → yt-dlp → FFmpeg → 打包/传输的思路 | https://github.com/pansong291/github-action-tasks | 仓库存在及项目描述已核对；流程细节来自早期审查记录，未重新逐文件核验 |
| setup-yt-dlp | 在 GitHub Actions 安装 yt-dlp 等下载工具 | https://github.com/AnimMouse/setup-yt-dlp | 仓库存在及项目描述已核对；本仓库正式工作流已引用其 v3 |
| video-downloader-skill | 面向 AI Agent 的 Python 视频下载工具候选 | https://github.com/viva-org/video-downloader-skill | 用户提供的原始对话明确给出项目与地址；尚未重新审计源码 |
| cat-catch | 浏览器视频资源捕获方向 | https://github.com/xifangczy/cat-catch | 用户提供的原始对话明确给出项目与地址；尚未重新审计源码 |

## 研究起因（用户补充原始对话）
最初目标是：用户随手发来 B站、YouTube、X 等视频链接，AI 自己读取视频内容并返回交流，而非仅批量总结网课。早期对话推荐 **LinkDigest**（https://linkdigest.dev/connect）作为多平台读取首选，**BibiGPT**（https://bibigpt.co/mcp）作为长视频学习备选；提到免费额度与接入状态，但这些收费和接入说法**未重新核验**。

用户此前回忆曾将「吉他谱免费」与某「视频分析模块付费」对比，这一更早的具体产品与收费信息仍未核实；不能直接认定就是 LinkDigest 或 BibiGPT。

随后为了减少第三方依赖、让 AI 获取视频素材，开始研究 GitHub Actions 视频下载。原始对话列出五个候选：
1. https://github.com/pansong291/github-action-tasks
2. https://github.com/AnimMouse/setup-yt-dlp
3. https://github.com/viva-org/video-downloader-skill
4. https://github.com/xifangczy/cat-catch
5. https://github.com/OtaDou/ytb-dl-bilibili-playwright-uploader

当时倾向参考第一个项目的云端任务架构，复用第二个安装组件；**视频获取是服务于 AI 视频理解的手段，不是最终目的**。

## 使用方式
后续先查本索引，再按需核对上游；明确区分「早期对话回忆」「当前已核对」「尚未核对」。视频分析与视频下载是不同能力：取得 MP4 并不代表 AI 已能理解画面和声音。
