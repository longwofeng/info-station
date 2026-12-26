# Video Fetcher｜2026-12-26 实验历史与错误路径（阶段归档）

> 状态：**云端 Bilibili 下载尚未跑通**。本文件记录已经观察到的证据、失效方案与复用方向；不把推测写成已确认根因。旧工作流源码移入 `archive/workflows/2026-12-26/`，不再作为 GitHub Actions 的可执行入口。正式入口 `.github/workflows/video-fetcher.yml` 暂不改动；`bilibili-ytdlp-validation.yml` 作为当前未通过的候选保留。

## 实测事实（不要混淆不同视频）

- 云端视频 `BV1TxSjzPEn8`：API 返回 CID `44786319844`。这是 Actions 验证对象。
- 本地浏览器抓取并完成合成的 CDN 资源为 `44623923282-1-100022.m4s`（视频）和 `44623923282-1-30216.m4s`（音频）；**与上述 BV/CID 不可认作同一视频**。
- 本地浏览器 CDN：普通整文件请求有 403；`Range: bytes=0-1023` 得到 206；512 KiB 分块下载视频 12,637,128 字节、音频 4,106,715 字节，FFmpeg 合成 MP4 16,844,609 字节，约 500 秒。成功依赖本地代理与浏览器实际签名 URL，**不能直接推导 Actions 成功**。
- 云端 Actions `51934377598`：API 成功，DASH 视频 4 路、音频 3 路；视频 CDN 主、备地址即使带明确 Range 仍均 403；未下载音轨/合成。
- 云端 Actions `51934693274`：yt-dlp `2026.12.12` 成功安装，但完整 BV 网页在提取阶段 HTTP 412；未到媒体下载。

## 已尝试的方法及代码问题

| 路径 | 关键代码/假设 | 实际问题 | 结论 |
|---|---|---|---|
| 短链、完整 BV 页、不同 UA/Referer | `yt-dlp --skip-download`、`curl`、`urllib` 对照 | 不同客户端/请求结果不同；仅换 UA 不能证明解决 | 保留身份探针数据，后续比较请求差异 |
| 旧渐进式 durl | `fnval=0`、`play['durl']`、要求 `status=='200'` | 不适用于已验证的 DASH 分轨方案；整文件 GET 在某些 CDN 返回 403 | 不再作为唯一下载路径 |
| 自写 DASH + Range | `fnval=16`；`Range: bytes={offset}-{end}`；`status==206` | 云端 API 解析成功，但两条 CDN 403 | Range 在本地有效，不能单独解决云端 |
| 直接新版 yt-dlp | `yt-dlp ... https://www.bilibili.com/video/BV1TxSjzPEn8` | 页面请求先返回 412，分块下载修复尚未得到机会验证 | 下一步优先复用成功 API 路径并检查提取器请求行为 |
| 本地音轨首次尝试 | 使用另一 BVID/CID 的音轨 URL | 与 500 秒视频资源不对应，下载失败 | 音视频必须属于同一播放资源 |
| MP4 能力、YouTube 烟雾测试 | 测试 Actions 下载、上传、读取链路 | 属于独立能力验证，不代表 Bilibili 已通过 | 历史保留，主入口不混入 |

## 关键错误片段（用于避免复犯）

```python
# 旧 durl 方案：不是通用 DASH 分轨下载
play = get(f'https://api.bilibili.com/x/player/playurl?bvid={bv}&cid={cid}&qn=16&fnval=0')
streams = play.get('durl') or []
# 错误假设：CDN 必须一次 GET 返回 HTTP 200 才可下载
if p.returncode == 0 and status == '200': ...
```

```python
# DASH Range 方案：逻辑方向正确，但云端实际仍返回 HTTP 403
headers = {**HEAD, 'Range': f'bytes={offset}-{end}'}
with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as r:
    assert r.status == 206
```

```bash
# 新版 yt-dlp：在网页提取阶段 HTTP 412，尚不能判断媒体分块是否可行
yt-dlp --verbose --merge-output-format mp4 \
  'https://www.bilibili.com/video/BV1TxSjzPEn8'
```

## 下一轮最小工作

1. 优先检查成熟 yt-dlp/BBDownT 的 API 解析、网页依赖、CDN 选择及下载请求；不重写已有功能。
2. 用**同一个 BV/CID**做 `curl` 与 yt-dlp 请求对照；记录 HTTP 版本、头、Cookie、重定向、CDN 主机；敏感 Cookie 不写公开日志。
3. 只保留一份当前验证工作流；每次 Actions 运行结束必须读日志，区分网页 412、API 失败、CDN 403、合成失败。
4. **只有云端实际产出可验证音视频 MP4 后**，才替换正式入口、收束历史候选。

## Actions 证据

- [DASH Range 云端 403（51934377598）](https://github.com/longwofeng/video-fetcher/actions/runs/51934377598)
- [yt-dlp 2026.12.12 网页 412（51934693274）](https://github.com/longwofeng/video-fetcher/actions/runs/51934693274)
- [本次历史工作流源文件](../../archive/workflows/2026-12-26/README.md)

**归档原则**：保留失败的原因和必要代码，不重复堆放执行日志；原始运行记录在 GitHub Actions / Git 历史可追溯。历史源码是参考，不应被 Actions 自动执行。
