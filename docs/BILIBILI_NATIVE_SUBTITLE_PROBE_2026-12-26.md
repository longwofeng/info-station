# B站原生字幕验证阶段记录（2026-12-26）

目标：仅验证 B站原生字幕，不执行 ASR；测试 BV1TxSjzPEn8。

## 已执行与可复核物证

- Run [51943608820](https://github.com/longwofeng/video-fetcher/actions/runs/51943608820)：直接 API 访问 HTTP 412，未获得字幕。
- Run [51944096619](https://github.com/longwofeng/video-fetcher/actions/runs/51944096619)：Playwright 首次探测受页面跳转影响，未完成完整观察。
- Run [51944690986](https://github.com/longwofeng/video-fetcher/actions/runs/51944690986)：页面数据成功读出 AID=117851184699914、CID=44786319844；播放器 /x/player/wbi/v2 HTTP 200，字幕轨道 0；/x/v2/subtitle/web/view HTTP 200，非 JSON。
- Run [51945325004](https://github.com/longwofeng/video-fetcher/actions/runs/51945325004)：字幕备用接口响应 Content-Type application/octet-stream、410 bytes，疑似 protobuf；仅观察到一个空的 bpx-player-subtitle-wrap 容器，不能证明存在可点击 CC 开关。
- Run [51945539573](https://github.com/longwofeng/video-fetcher/actions/runs/51945539573)：该次未重现备用接口请求；主播放器字幕轨道仍为 0。
- Run [51945708205](https://github.com/longwofeng/video-fetcher/actions/runs/51945708205)：备用接口曾返回 application/octet-stream、2 bytes（0a00，空消息）；手动以 aid/cid 请求返回 application/json、46 bytes；播放器字幕轨道 0。未获得字幕正文。

## 结论

STATUS: NATIVE_SUBTITLE_NOT_OBTAINED / BROWSER_PROBE_EXECUTED / ASR_NOT_RUN

本视频的匿名浏览器会话尚未暴露可用原生字幕轨道。不能把「DOM 中存在字幕容器」等同于「播放器显示字幕」；也不能以 HTTP 200 认定有字幕。410 字节二进制响应尚未用权威 schema 解码，不能断言其具体内容。

下一步需要：1）找到已人工确认在无登录浏览器中可打开 CC 并显示字幕的 B站视频作正向样本；2）在实际字幕开关交互中观察网络请求，确认响应 schema；3）若只有登录后可见，再由用户决定是否提供安全的会话凭据。不得要求用户直接提供密码或把 Cookie 提交到公开仓库。

所有运行均未启动 ASR，未下载识别模型。
