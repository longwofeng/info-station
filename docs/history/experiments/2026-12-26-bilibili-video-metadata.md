# B站视频详情云端读取验证（2026-12-26）

- 视频：BV1TxSjzPEn8
- 首轮失败：https://github.com/longwofeng/video-fetcher/actions/runs/51940951599
- 补验成功：https://github.com/longwofeng/video-fetcher/actions/runs/51941048427
- 提交：ad33bcbbe158f7c01a40335fecdf38aac35ab4f1

## 结果
**PASS（该视频的视频详情字段）**。直接请求 `/x/web-interface/view` 返回 HTTP 412；浏览器主页面也返回 HTTP 412，未捕获成功的 API 响应。Playwright 在页面跳转后重试读取 `window.__INITIAL_STATE__.videoData`，成功获得完整字段。

- 标题：我发现部署碳基小模型的时候，很舒服
- 发布时间：2026-12-26 14:26:32 +08:00
- UP主：Gemini-Official（UID 3546823618726359）
- 时长：333 秒
- 播放：47719、点赞：2357（采集时）
- 视频简介：

> 我在网上搜了点部署碳基小模型的教程，极其极其认真地钻研了一下。
> 结论：部署三分钟，运维十八年。预训练一年，在肚子里；后训练十八年，在你家里喵。
>
> 部署前请确认：两台设备都是成年版，都亲手点过同意。
> 画面和配音由 AI 生成，纯属娱乐。

## 边界
未请求 UP 主主页、个人签名、评论、音频。单一视频成功，不代表其他视频或未来页面结构稳定可用。正式下载工作流未修改。原始 JSON 保存在该运行的 `bilibili-video-metadata` artifact（3 天保留）。
