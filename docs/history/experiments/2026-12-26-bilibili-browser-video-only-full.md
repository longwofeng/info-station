# B站云端完整视频轨道下载：第三步结果

- 日期：2026-12-26
- 视频：BV1TxSjzPEn8
- GitHub Actions：https://github.com/longwofeng/video-fetcher/actions/runs/51939215803
- 代码提交：5bd1d68261f5dd71370a1a50ecf7c526efa5b7d4
- 复用候选工作流：.github/workflows/bilibili-ytdlp-validation.yml
- 结果：**PASS（仅视频轨道完整下载）**

## 实际证据
- Playwright Chromium 页面主请求 HTTP 412，但成功取得视频轨道的带时效下载地址。
- 使用显式闭区间 HTTP Range 分段读取视频轨道。
- 预期视频大小：4,262,668 字节；实际保存：4,262,668 字节；两者一致。
- FFprobe 验证文件内有 video 流、没有 audio 流。
- 工作流与证据上传步骤均成功；产物名 `bilibili-video-only-full-test`，保留 3 天。
- 未下载音频，未合成 MP4，未修改正式下载工作流。

## 结论边界
证明本次固定视频在 GitHub 云端通过浏览器获取地址后，能够完整下载视频轨道；**不代表所有 B站视频都可用，也不代表 AI 已能读取或理解视频**。主页面 412 与嵌入播放信息可用并存，不能把 412 直接等同于整站下载不可行。

## 后续
如获用户授权，再研究音频轨道与 MP4 合成及 AI 视频读取。不要把签名 URL 或 Cookie 写入公开仓库或日志。
