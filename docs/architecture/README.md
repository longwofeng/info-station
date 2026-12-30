# 信息驿站当前架构

客户端通过 HTTP API 或 MCP 调用[网关](../../gateway/)。网关验证密钥、记录任务，并向 GitHub Actions 派发处理请求。维护者也可通过[请求文件](../../requests/)直接触发工作流。

- [视频工作流](../../.github/workflows/video-fetcher.yml) 调用[视频模块](../../modules/video/)，生成阅读包和可复用的视频素材。
- [文章工作流](../../.github/workflows/article-fetcher.yml) 调用[文章模块](../../modules/article/)，生成正文、图文映射和可选配图。
- [公共核心](../../core/) 负责素材复用与临时产物清理。[第三方源码及许可](../../third_party/) 保留上游来源。

客户端保存任务号，查询状态并读取所需产物。是否继续补读由客户端决定。网关默认在内存中记录任务，任务号的恢复期限和 GitHub 产物的到期时间分别计算。公开工作流与产物可能被他人查看。

[接口约定](../api/) · [部署配置](../deployment/)
