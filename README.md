# 信息驿站 · Info Station

面向 AI Agent 的轻量级信息中转工具：按需获取公开网络内容，整理为可阅读材料，临时保存并自动清理。用户分享链接，助手按需读取；驿站不额外调用大模型，也不承担长期内容收藏。

## 直接使用信息驿站

**[还没有访问密钥？到这里留言申请 →](https://github.com/longwofeng/info-station/issues/1)**　·　[接口参数和示例](gateway/#http-api)　·　[检查服务状态](https://info-station-gateway.onrender.com/health)

已有密钥可直接接入，无需自己部署、开通模型 API 或提供 GitHub 令牌。调用服务无需 GitHub 账号，公开留言需要登录 GitHub。只提交公开链接，工作流记录和素材可能公开可见。

| 接入方式 | 地址 |
| --- | --- |
| 远程 MCP（Streamable HTTP） | `https://info-station-gateway.onrender.com/mcp` |
| HTTP API 基础地址 | `https://info-station-gateway.onrender.com/v1/` |

### 方式一 · 给 AI 客户端配置 MCP

在客户端添加远程 MCP 服务。选择 HTTP，填写上方 MCP 地址，添加请求头 `Authorization`，值为 `Bearer YOUR-KEY`。把 `YOUR-KEY` 换成驿站密钥，保留 Bearer 后面的空格。支持 JSON 配置的客户端可参考下例，字段以客户端要求为准。

```json
{
  "mcpServers": {
    "info-station": {
      "type": "http",
      "url": "https://info-station-gateway.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer YOUR-KEY"
      }
    }
  }
}
```

连接后应能看到 `submit`、`status`、`overview`、`list`、`read` 五个工具。试着对 AI 说：

> 请用信息驿站阅读 https://b23.tv/3J33Pxk ，等任务完成，结合画面和可用字幕概括内容。再补看第 83 秒开始的 8 秒，告诉我画面有什么变化。

### 方式二 · 直接调用 HTTP API

以下示例适用于 PowerShell 7。先验证密钥，再提交视频并读取概览。密钥在本机提示时输入，别把它写进聊天或公开脚本。

```powershell
$base = 'https://info-station-gateway.onrender.com/v1'
$key = Read-Host '输入驿站访问密钥' -AsSecureString
function Invoke-StationRequest($action, $data) {
    Invoke-RestMethod -Uri "$base/$action" -Method Post -Authentication Bearer -Token $key -ContentType 'application/json' -Body ($data | ConvertTo-Json -Compress) -TimeoutSec 120
}
Invoke-StationRequest whoami @{}
$job = Invoke-StationRequest submit @{url='https://b23.tv/3J33Pxk'}
$job.task
for ($i = 0; $i -lt 40; $i++) {
    $result = Invoke-StationRequest overview @{task=$job.task; wait=35}
    $result.status
    if ($null -ne $result.artifacts -or $result.status -eq 'dispatch_unknown') { break }
}
$result.text
$result.pictures | Select-Object file, mime
```

- **连接慢**：免费实例休眠后首次请求可能超过 50 秒。建议超时设为 120 秒。已有任务号时继续查询原任务，避免重复提交。
- **401**：检查密钥和 Bearer 格式。健康检查只表示服务在线，验证密钥用 `POST /v1/whoami`。
- **多人使用**：每人独立密钥便于单独撤销。共用组密钥时可加 `X-Station-User` 标签区分任务，标签由用户自行填写，不提供身份验证。
- **更多用法**：[文章配图、全片和局部阅读、按时间取图、下载原始文件](gateway/#http-api) · [管理员部署](gateway/#管理员部署) · [联调记录](gateway/RESULTS.md)

## 渐进式信息获取 · 按需深入阅读

视频阅读默认采用 L1 快速浏览：先通过 `submit` 和 `overview` 获取基础信息（L0，如标题、元数据、可用封面）及 L1 阅读材料（六帧画面、可用字幕）。L0 是基础信息层，不是独立的 API 请求级别。

AI 可根据已有材料自主决定是否继续请求，无需默认加载全片：

- **L2 全片阅读**：需要更完整的画面与时间索引时，指定 `level: L2`。
- **L3 局部复看**：发现疑问或重要细节时，指定 `level: L3`、起始时间、时长、采样帧率及拼图规格，可按需开启 OCR 或语音转录。无需先执行 L2。
- **已有材料补读**：通过 `list` 和 `read` 按需获取文件或时间范围内的已有材料，优先复用，减少重复抓取和上下文消耗。

拼图便于快速理解连续画面，但缩放和有损压缩可能降低单帧细节。发现文字或画面不清晰时，可先利用现有 L3 参数缩小复看范围；按指定时间直接获取原始分辨率单帧属于后续改进方向，目前不作为已交付能力承诺。

## 当前能力

| 模块 | 当前状态 | 使用说明 |
| --- | --- | --- |
| 视频 | B 站 L1 快速浏览、L2 全片阅读、L3 局部复看；可选 OCR、语音转录 | [视频模块](modules/video/) · [实测与局限](docs/V2_PROGRESS.md) |
| 文章 | 微信公众号正文、图文混排、按需下载配图；三篇真实文章已验证 | [文章模块](modules/article/) · [实测回执](docs/modules/article/ARTICLE_FETCHER_01.md) |
| 公共存储与清理 | 视频与文章共享临时产物管理，真实删除已验证 | [公共基础设施](core/) · [清理测试](.github/workflows/cleanup-check.yml) |
| RSS | 暂缓，按实际需求扩展 | [预留模块](modules/rss/) |

## 仓库维护者使用 GitHub Actions

| 需求 | 请求入口 | 正式工作流 |
| --- | --- | --- |
| 视频快速浏览 | [requests/video.txt](requests/video.txt) 写入一行公开链接 | [Video Fetcher](https://github.com/longwofeng/info-station/actions/workflows/video-fetcher.yml) |
| 视频全片或局部阅读 | [requests/review.json](requests/review.json) | 同上 |
| 公众号文章阅读 | [requests/article.json](requests/article.json) | [Article Fetcher](https://github.com/longwofeng/info-station/actions/workflows/article-fetcher.yml) |

具有仓库写入权限的助手或用户单独修改对应请求文件并提交 main，等待工作流完成后读取 Artifacts。相同 JSON 请求可增加 request_id 重新触发；视频也支持手动工作流输入。

### 视频

全片阅读：

```json
{"url":"https://b23.tv/3J33Pxk","level":"L2"}
```

局部复看：

```json
{"url":"https://b23.tv/3J33Pxk","level":"L3","start":83,"seconds":8,"fps":2,"grid":"2x2","ocr":true}
```

默认优先原生字幕，OCR 与语音转录按需开启。已有材料足够时直接复用，不重复下载。完整参数、复用规则及阅读索引见[视频使用手册](docs/modules/video/USAGE.md)。

### 公众号文章

```json
{"url":"https://mp.weixin.qq.com/s/...","images":true}
```

images 默认 false，仅获取正文与图片地址；true 下载支持的图片并保留图文顺序。读取 article-review 中的 article.md、article.json、images.json 及可选 images/。遇验证或不可用文章时报告实际失败，不保证所有公众号可达。目前不提供文章搜索或 RSS 订阅。

## Agent 调用方执行规范

**用户分享链接即表示希望助手获取并实际阅读内容。** 这项约定适用于使用驿站的视频、文章及未来模块的所有 AI Agent 和自动化工具，不只限于某个聊天助手。

- 优先复用现有有效产物；需要提交时记录并持续跟踪对应工作流 run。
- 排队或运行时通常每隔 **5～10 秒**查询一次，合理等待；不得把中间状态当作最终交付，也不得因暂时没有产物而重复提交同一请求。
- 成功后**实际下载、解压、阅读**所需 Artifacts；若材料不足，优先复用已有素材并自主补读。
- 常规状态查询、产物下载及故障排查由调用方负责；只有完成实际阅读、无法自行解决的错误、合理超时或确需用户参与时，才结束本轮回复。
- 工作流成功不等于内容已读；工具能力不足时如实说明，不得虚构阅读结果。

完整合同与职责划分：[Agent 异步任务执行约定](docs/AGENT_EXECUTION.md)。GitHub Actions 负责产物生成；轮询与阅读由调用方实现，驿站不额外调用大模型。

## 临时产物

| 产物 | 内容 | 默认保留 |
| --- | --- | --- |
| review | 视频信息、截图、字幕及按需增强阅读材料 | 5 天 |
| fetched-video | 视频及可用元数据 | 1 天 |
| article-review | 文章正文、元数据、图片清单及可选图片 | 1 天 |

正式任务调用公共清理；剩余占用达到 400 MiB 时按现有策略提前清理，目标释放当时占用的 40%。详细规则见[视频使用手册](docs/modules/video/USAGE.md)。公开仓库请勿提交私人链接、Cookie、密钥或带访问凭据的地址；删除产物不清除提交历史。

## 项目导航

- [整体架构 V0.2](docs/architecture/INFO_STATION_V0.2.md) · [外部执行环境隐私保护方案](docs/security/EXTERNAL_EXECUTION_PRIVACY_PLAN.md) · [项目资料](docs/)
- [视频增强阅读](docs/ENHANCED_READING.md) · [文章研发回执](docs/modules/article/ARTICLE_FETCHER_01.md)
- [公共基础设施](core/) · [外部参考](docs/external-references/) · [第三方原始源码](third_party/)
- [测试](tests/) · [历史归档](archive/) · [历史记录](docs/HISTORY.md) · [MIT 许可](LICENSE)

第三方原始源码留档与实际业务版本分离，实际继承代码可按需要修改，保留上游许可及版权声明。

当前以实际使用为主，后续根据真实需求补充能力和修正问题。现有实测范围及未覆盖场景见各模块回执。
