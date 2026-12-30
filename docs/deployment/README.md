# 管理员部署

仅用于小范围受信任的客户端。提交的链接、工作流记录及产物按公开仓库规则处理，勿传私人链接、令牌或 Cookie。访问密钥只控制此服务，不能使 GitHub 产物私有。

[用 Render Blueprint 创建服务](https://dashboard.render.com/blueprint/new?repo=https://github.com/longwofeng/info-station)。检查方案为 Free。仅在平台的 GH_TOKEN 保密字段填写限定 longwofeng/info-station 单仓库的 GitHub fine-grained token，Actions 读写，Metadata 只读。无需 Contents 写入。不要将令牌放入聊天、客户端或仓库。首次部署自动生成 STATION_KEYS，后续可用逗号分隔多个独立随机密钥，每人一个，至少 32 字符。移除相应项即可撤销。关闭自动部署，更新后手动部署。

也可在 Python 3.12 上预设 GH_TOKEN、STATION_KEYS，运行 python gateway/server.py，默认监听 127.0.0.1:8080。网关默认最多同时处理 8 个连接，超出时返回 HTTP 503 和 Retry-After: 3；可用 STATION_MAX_CONNECTIONS 调整，范围 1–64。公网必须放在 HTTPS 反向代理之后，并在代理层继续限制请求速率及读取超时。单进程，可设置 STATION_DB 到持久目录的 SQLite 路径。GET /health 只检查进程。浏览器带 Origin 时需显式设置 STATION_ORIGIN 为唯一可信来源。优先使用服务端 Agent。

## 按密钥配置滚动小时任务额度（C03）

每把个人密钥或共享组密钥都有独立的滚动 60 分钟新任务额度。未配置时默认 **600 次/小时**，这是网关在 2026-12-30 明确提升后的默认值；旧部署文档中的共享组 30 次是早期口径，现已统一更正。每个共享组密钥计一份额度，组内所有 `X-Station-User` 标签共同消耗，不会因自报标签而获得独立额度。不同个人密钥、不同共享组密钥互不占用额度。

配置方式使用稳定的内部密钥 ID：

1. 使用管理员只读接口 `GET /_admin/v1/keys` 查询每把业务密钥的 `key_id`。
2. 在网关服务端环境中为需要调整的密钥新增 `STATION_QUOTA_<key_id>=<整数>`，例如 `STATION_QUOTA_0123456789abcdef01234567=120`。
3. 保存后重新部署/重启生效。未配置的其他密钥继续使用 600，不受影响。

额度值允许 0–1,000,000 的整数；0 表示该密钥不能派发新任务。未知 key_id、格式错误或超出范围的配置会拒绝启动，避免拼错后静默回退默认值。额度配置不含密钥明文，也不改变业务密钥、MCP/API 请求格式或管理员认证方式。内部 key_id 对应凭据摘要，密钥轮换后会产生新 ID，旧 ID 配置需一并清理。

额度只计算成功预留的新工作流任务：L1/L2/L3 视频、文章和显式高清单帧任务均计一次。轮询、状态查询、重复提交复用、重复读取、缓存命中和普通 API/MCP 请求不额外扣任务额度。任务预留后若上游明确拒绝派发（HTTP 4xx），该预留记录会删除，不占额度；网络结果未知时保留原任务号，继续查询原任务，不自动重派发，也不重复计数。滚动窗口按当前实例 SQLite 中的任务创建时间计算；当前实例默认 `:memory:` 时，重启会清空历史额度记录，长期账本/跨重启额度连续性由 C04 评估，不应将其误报为跨重启持久额度。

管理员 `/keys` 返回每把密钥的 `hourly_task_limit`；`/summary` 的 `tasks_by_key` 返回 `hourly_used`、`hourly_limit` 和 `hourly_remaining`，供 P1-D 直接展示。API/MCP 请求量继续由 A 的独立事件账本统计，不与任务额度混算。

## 独立管理员只读接口（C02）

管理员身份与个人/共享业务密钥完全分离。仅在网关服务端环境变量中配置 `STATION_ADMIN_KEYS`，值为一把或多把逗号分隔的独立随机密钥（每把至少 32 个可打印 ASCII 字符，建议 64 位十六进制）。不得复用 `STATION_KEYS`、`STATION_SHARED_KEYS`、任何个人/组密钥或 GitHub Token。管理员密钥不发给普通 Agent，不写入仓库、URL、日志或客户端业务配置。删除密钥并重新部署即可撤销；当前不支持热加载。未配置时管理员接口关闭，不影响原业务 API/MCP。

管理员只读入口使用单独的服务端路由，不属于公开业务 API/MCP 工具：

- `GET /_admin/v1/summary`：数据覆盖、事件数量、任务数量及按内部密钥 ID 汇总的任务数。
- `GET /_admin/v1/keys`：仅列出内部密钥 ID 与 personal/shared 类型，不返回密钥或环境变量名称。
- `GET /_admin/v1/events?limit=50`：最近请求事件，limit 为 1–200；只返回允许字段，不返回 URL、请求正文、Authorization、Cookie 或成员自报标签。

使用 `Authorization: Bearer <管理员密钥>`。管理路由只接受 GET；POST 返回 405。无凭据或错误凭据返回 401；有效业务密钥（无论个人、共享或伪造成员标签）返回 403。健康检查仍是独立的 `GET /health`，不需要管理员密钥。所有管理响应使用 `Cache-Control: no-store`。接口只读，不会派发工作流、生成高清帧、修改密钥或删除数据。SQLite 未配置 `STATION_DB` 时，摘要明确标记 `process_memory`，不能把当前进程内记录误认为长期账本。

## 个人与多人接入

在 Render 服务 Environment 设置变量，保存并部署后生效。每个值使用独立的随机密钥，建议 64 位十六进制。禁止使用 GitHub 令牌。密钥不能同时属于两种模式。

- STATION_KEYS 兼容原来的英文逗号分隔列表，每把密钥独立。单独命名可用 STATION_PERSON_用户名。保留首个旧版自定义变量兼容。其他任意后缀为 _KEYS 的变量不会自动获权。
- STATION_SHARED_KEYS 或 STATION_GROUP_组名 用于多人共用。同组共用一把密钥和同一份滚动小时任务额度；X-Station-User 仅用于任务分区，不会拆分额度。多个逗号分隔的值代表多把独立组密钥。未配置单独额度时，所有密钥（包括共享组）沿用每小时 600 个新任务的默认值。
- 两种模式都使用 Authorization: Bearer 密钥。共用时默认共享任务和去重记录。需要分开任务时，在 API 和 MCP 的每次请求增加 X-Station-User 请求头，使用 1–64 位英文字母、数字、点、下划线或短横线。标签由客户端自行填写，组员可以模仿，不能作为身份认证。需要独立撤销或严格区分时用个人密钥。个人模式忽略该头。
- POST /v1/whoami，JSON 请求体 {}，返回 mode（personal 或 shared）和 member，不返回密钥。401 表示鉴权或标签不合法。删除密钥并重新部署即可撤销，共享密钥撤销影响整组。只保存不会立即更新运行实例。

[接口说明](../api/) · [Render 配置](../../render.yaml)
