# 微信公众号文章阅读与 RSS 外部参考

日期：2026-12-27。状态：候选资料归档，未实施、未运行上游程序、未验证 Actions 网络可达性。

## 单篇文章阅读（优先）

| 项目 | 入口及借鉴方向 | 核查与局限 |
| --- | --- | --- |
| agent-wechat-reader | [仓库](https://github.com/Githun1314/agent-wechat-reader)；[脚本入口](https://github.com/Githun1314/agent-wechat-reader/tree/HEAD/skills/wechat-article-reader/scripts)；Python 标准库、正文结构、Markdown/JSON/HTML/trace 临时输出 | README 已读，仓库标记 MIT；不要求账号或密钥，遇验证停止；源码和云端实测待查 |
| wechat-article-reader | [仓库](https://github.com/Rudy-114/wechat-article-reader)；CLI/MCP/HTTP/Skill，结构化正文、可选配图、失败分类 | README 已读，仓库标记 MIT；明确依赖本地网络成功条件，云端 IP 可能失败；浏览器验证需人工，不作为无人值守方案 |
| wechat-articles | [仓库](https://github.com/johan-oilman/wechat-articles)；普通请求与 Playwright 双模式、文章搜索 | README 已读，声明 MIT，仓库许可元数据为空，许可文件待核查；性能与稳定性未验证 |

## RSS 订阅（后续按需）

| 项目 | 入口及借鉴方向 | 核查与局限 |
| --- | --- | --- |
| WeWe RSS | [候选仓库](https://github.com/cq0206/wechat2rss)，其 README 指向 [上游](https://github.com/cooderl/wewe-rss)；微信读书订阅、RSS/Atom/JSON、OPML | 候选 README 已读，仓库标记 MIT；涉及服务与数据库部署，上游当前状态待核查 |
| WeRSS | [仓库](https://github.com/rachelos/we-mp-rss)；订阅管理、Markdown/PDF、RSS、API | 仓库描述已核对，README.md 读取返回 404；许可 NOASSERTION，具体实现待查 |
| Wechat2RSS | [仓库](https://github.com/xiayanzheng/Wechat2RSS)；公众号转 RSS | 仓库描述已核对，README.md 读取返回 404；许可与功能待查 |

## 继承方向

优先解决用户分享单篇公开文章后助手可阅读的问题，不要求用户配置账号、密钥或常驻服务。候选方案在现有驿站内增加独立文章处理链，复用 Actions、临时产物及清理机制，不改变视频链路。正文、元数据、按顺序排列的可用图片是候选输出；图片按需获取。遇访问验证或不可用页面如实返回失败，不自动破解验证。

后续先直读前两个项目的获取及解析源码和许可，再以用户提供的公开文章验证云端普通请求及必要的浏览器读取；区分网络访问失败和正文解析失败。RSS 不作为单篇阅读的前置条件。文章大小尚未实测，不能假定含图文章必然小于 1 MB。

本次仅保存公开项目入口及自有总结，不保存文章正文、私人链接、凭据，不修改程序、不启动实验、不新建仓库。
