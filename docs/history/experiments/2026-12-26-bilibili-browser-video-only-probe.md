# B站云端浏览器：仅视频地址与小范围读取实验

- 日期：2026-12-26
- 测试视频：BV1TxSjzPEn8（与先前云端失败案例一致）
- 工作流：.github/workflows/bilibili-ytdlp-validation.yml（复用唯一候选）
- 提交：000e068442ebdfe3e1dd297fb3816a8728cf3a1f
- 运行：https://github.com/longwofeng/video-fetcher/actions/runs/51938864748
- 运行结论：GitHub Actions success；**视频 URL 获取及 1024 字节 Range 读取成功，不代表完整视频下载成功**。

## 两条路线对照
1. yt-dlp（仅提取信息，--skip-download --dump-single-json -f bv*）：返回码 1，B站网页 HTTP 412；未取得视频地址。
2. Playwright Chromium：主页面 HTTP 412，但浏览器页面内的播放信息仍提供视频 DASH 地址；观察到 bilivideo.com 域的多次媒体 HTTP 206 响应（监听规则不应被视为所有请求都已独立确认仅视频）。
3. 从浏览器取得的 DASH **视频轨道**地址发出独立 HTTP Range: bytes=0-1023：HTTP 206，收到 1024 字节，Content-Range 存在。

## 范围与保密
- 不下载音频，不合成 MP4，不执行完整视频下载；只读取视频开头 1 KiB 用于可访问性证明。
- 仅记录状态码、域名和是否取得地址，不在仓库或公开日志保存带签名的视频 URL、Cookies 或密钥。
- 视频地址带时效签名，后续正式下载须在运行时重新获取。

## 后续独立第三步（未执行）
在同一云端环境用浏览器取得的视频轨道 URL，按合理分段方式完成**仅视频**下载，核验字节总量、媒体流可读性；用户后续授权再决定是否下载音频、合成完整 MP4。正式工作流保持不变。
