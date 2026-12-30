# P1-A 网关可靠性与请求记录

2026-12-30 · [任务分工](../tasks/P1.md) · [审查原文](../reviews/2026-12-30_网关源码审查与补测.md) · [PR #8](https://github.com/longwofeng/info-station/pull/8)

基线 `2bb71f9963d224e772a1aa6f8caed976de9db954`，代码 [9db73ba0](https://github.com/longwofeng/info-station/commit/9db73ba0b7e2d19d1cc9256ab2d7afa8a4e7a3e7)。在 default-test 复用现有分支。未修改工作流、部署配置、密钥或生产产物。

## 行为变化

- 01　明确失败、取消、超时或产物失效后主动重提可创建新任务并计入额度。同一时刻竞争的请求核对最新任务，复用竞争方已经预留的任务。派发结果未知时继续查询原任务。
- 02　过载返回合法的 HTTP 503，客户端可解析 Retry-After 及报文结束。
- 03　MCP 文本不在 UTF-8 字符中间截断，调用方按 next 续读。HTTP 文件读取保留原字节边界。
- 07　终止且缺少所需素材时，读取接口保留任务状态和素材状态。客户端应判断返回类型与 status，仍允许读取幸存的部分素材。
- 08　先按区间及类型筛选，再限制最多 5000 个结果。归档本身的安全上限保持不变。

## P1-D 可复用的计量口径

网关对每个请求写一条 station_usage JSON，同时保留在现有 SQLite 的 request_events 表。ts 为 Unix 秒，elapsed_ms 为网关请求耗时，response_bytes 为已写入的响应正文字节，不代表平台总流量。内部 key_id 按密钥生成，共享组不按自报成员拆分。task_id 为内部关联标识，不能用作客户端任务票据。

- 分开统计 business、poll、control、management、health、denied、invalid 及未分类请求。connection_rejected 是解析 HTTP 前拒绝的连接，不能计入个人请求。轮询计请求，不能按请求数累加任务。
- submission=new 记录本地新任务，reuse 表示复用。dispatch 区分 accepted、unconfirmed、rejected。通过 task_id 关联后续事件，按非空 run 去重统计已观察到的实际运行。没有后续查询的未确认派发不能视为已运行。source_run 表示请求复用的源运行。
- HTTP 状态、MCP 结果和业务状态分别记录。事件不保存原始请求头、链接、正文、文件名、密钥或任务票据。原有任务表仍需保存请求参数。
- 每 128 条清理一次，保留最近约一万条。默认内存库在实例重启后清空，日志保留另受平台限制。长期账本、时区汇总和后台查询留给 P1-C/D。

## 验证记录

- 本地 Python 3.12，网关 23 项、文章 4 项、短链 4 项通过。新增 9 项网关测试，使用模拟上游和真实本地 HTTP 套接字。
- 同一批 12 次本地 HTTP 请求记录 12 条事件，1 次新建、1 次重复提交、3 次同任务轮询，仅 1 次模拟派发。另验证错误密钥、跨用户访问、MCP 工具报错和 raw 字节数。
- 手动补测 5001 个文件筛出 1 张图片，真实 1 MiB 边界的中文与四字节字符共 5 种切分正确。并发重提用例重复 25 次通过。
- [GitHub 网关测试](https://github.com/longwofeng/info-station/actions/runs/52682207570) 日志确认 23 项通过。
- [同期视频 V2 回归](https://github.com/longwofeng/info-station/actions/runs/52682203103) 通过。该工作流使用合成视频和测试音频，未派发用户业务。

未验证 Render 实际部署、真实客户端及长期持久化。大图、ZIP 缓存、重启去重等仍属后续任务。
