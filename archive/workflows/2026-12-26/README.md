# 历史 Actions 工作流（2026-12-26）

本目录保存从 `.github/workflows/` 移出的实验源码。**不是可执行的 GitHub Actions 入口**，也不表示实验通过。

| 文件 | 目的 |
|---|---|
| `bilibili-smoke-test.yml` | 412、短链/完整 BV、UA/Referer 诊断 |
| `bilibili-identity-probe.yml` | 不同客户端身份对 B 站 API 的影响 |
| `bilibili-real-mp4.yml` | 旧 `durl` 整文件下载方案 |
| `bilibili-dash-range-test.yml` | DASH Range 云端 403 对照 |
| `mp4-read-test.yml` | GitHub MP4 样本读取能力 |
| `youtube-smoke-test.yml` | YouTube 下载能力烟雾测试 |

六份文件迁移前后内容逐字一致，历史提交仍可在 Git 中追溯。

结论、失败代码、实验链接参见 [Bilibili 下载历史归档](../../../docs/experiments/2026-12-26-bilibili-download-history.md)。

当前仍在 `.github/workflows/` 的 `video-fetcher.yml` 为原正式入口（未改），`bilibili-ytdlp-validation.yml` 为尚未通过的验证候选；**没有云端下载成功的结论**。
