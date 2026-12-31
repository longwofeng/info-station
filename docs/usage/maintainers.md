# 仓库维护者使用 GitHub Actions

| 需求 | 请求入口 | 正式工作流 |
| --- | --- | --- |
| 视频快速浏览 | [requests/video.txt](../../requests/video.txt) 写入一行公开链接 | [Video Fetcher](https://github.com/longwofeng/info-station/actions/workflows/video-fetcher.yml) |
| 视频全片或局部阅读 | [requests/review.json](../../requests/review.json) | 同上 |
| 公众号文章阅读 | [requests/article.json](../../requests/article.json) | [Article Fetcher](https://github.com/longwofeng/info-station/actions/workflows/article-fetcher.yml) |

具有仓库写入权限的助手或用户单独修改对应请求文件并提交 main，等待工作流完成后读取 Artifacts。相同 JSON 请求可增加 request_id 重新触发；视频也支持手动工作流输入。

## 视频

全片阅读：

```json
{"url":"https://b23.tv/3J33Pxk","level":"L2"}
```

局部复看：

```json
{"url":"https://b23.tv/3J33Pxk","level":"L3","start":83,"seconds":8,"fps":2,"grid":"2x2","ocr":true}
```

默认优先原生字幕，OCR 与语音转录按需开启。已有材料足够时直接复用，不重复下载。完整参数、复用规则及阅读索引见[视频使用手册](video.md)。

## 公众号文章

```json
{"url":"https://mp.weixin.qq.com/s/...","images":true}
```

此工作流入口的 images 默认 false（外部网关默认 true），仅获取正文与图片地址；true 下载支持的图片并保留图文顺序。读取 article-review 中的 article.md、article.json、images.json 及可选 images/。遇验证或不可用文章时报告实际失败，不保证所有公众号可达。目前不提供文章搜索或 RSS 订阅。

## 管理面板与资料阅读（P1-D05）

- 管理总览：`/admin`。
- 资料阅读：`/admin/materials`。也可从管理面板的业务记录点击“资料阅读”直接进入对应任务。
- 使用独立管理员密钥连接；页面凭据仅保留在当前页面内存，退出后清理。
- 打开资料、读取字幕、浏览拼图/图片、预览及下载原图只读取已有 Artifact 或有效缓存，不会自动派发媒体工作流。
- 视频时间定位优先使用增强片段索引；没有增强索引时使用现有 SRT 字幕时间线。
- 高清帧必须手动点击“显式获取高清帧”。管理员新建的 frame-only 任务归入独立管理成本，不占用原业务密钥的小时额度；其来源视频必须是已有成功且未过期的 fetched-video Artifact。
- 素材过期、缺失或工作流状态未知时，页面显示实际状态；不会静默重新抓取整段视频。
- 当前第一版是管理员授权入口；普通业务用户网页认证/导航尚未纳入 P1-D05。Render 生产环境未部署，候选功能不代表线上已启用。
