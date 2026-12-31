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

## 系统状态与平台资源（P1-D06）

- 管理面板 `/admin` 连接独立管理员密钥后，进入“系统资源 · D06”，手动点击“读取系统资源”。
- 当前进程 RSS、运行时间、可读取的 cgroup 内存、缓存目录、SQLite 文件及实例文件系统容量来自当前网关实例；文件系统可用空间不等于 Render 套餐剩余额度。
- 缓存命中/未命中、并发合并命中及 ZIP 下载量是账本保留期内已记录事件的累计值；不能直接当作当前缓存命中率。
- GitHub Actions 显示最近最多 100 次运行的墙钟耗时，不等同 GitHub 计费分钟，也不代表完整历史。
- GitHub Artifact 容量来自 Actions Artifact API 的有效产物 `size_in_bytes` 汇总；这不是 Render 存储用量。若分页覆盖不完整，页面会标注部分库存。
- Render 实际 CPU、内存、带宽、磁盘及 Free 月度用量只有在接入可核实的平台指标来源后才能显示；当前明确显示不可获取，不使用套餐上限推算实际剩余量。
- 所有统计均为只读、按需请求；不会自动轮询或触发媒体工作流。Render 生产服务尚未部署 D06 候选版本。

## P1 阶段整体验收（D07）

D01～D07 的候选管理面板已完成受限阶段验收，详细范围和未覆盖边界见 `development/reports/P1-D07.md`。

- 总览、业务记录、密钥用量、资料阅读和系统资源沿用同一独立管理员身份；所有管理接口只读，按需请求，不自动轮询或触发媒体任务。
- 业务密钥按稳定 key_id 分组；共享密钥成员标签不是独立认证身份。管理员身份独立于业务密钥。
- 统计日界线为 UTC。账本覆盖起点、保留期、写入失败和存储模式必须一起解释；覆盖不足时未知值不得补零。
- SQLite 文件模式跨进程重启验证通过，但这不代表 Render Free 生产环境具备持久存储。Render Free 的进程内存账本仍不保证跨休眠/重启/重新部署连续。
- D06 的 GitHub Actions 墙钟耗时不等于计费分钟；GitHub Artifact 大小不等于 Render 存储量；Render 实际平台用量目前不可获取。
- 候选阶段完成不等于生产已上线。C06 记录的 Live SHA 与候选版本差异仍然存在；合并 main、部署 Render、配置生产管理员密钥或启用付费持久存储均须另行授权。
- D07 桌面/手机验收为 Chromium 1440×900 与 390×844 视口，不等于实体手机或线上生产验收。
