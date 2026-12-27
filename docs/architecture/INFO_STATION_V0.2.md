# 信息驿站整体架构 V0.2

2026-12-27。继承 V0.1，仓库已更名 info-station。实际目录：modules/video/providers/bilibili（平台获取）、providers/generic（待验证）、reading（通用阅读）；core/storage（视频素材复用）、core/cleanup（公共清理脚本）、core/routing（预留）；modules/article、modules/rss、third_party、tests 为后续扩展。请求及正式工作流路径不变。

原 scripts 的 16 个 Python 文件已逐字节迁移，旧目录删除。迁移提交 1fb017558eaab3ae87610bce7a64021629542203 的四项自动测试成功。清理从工作流提取，规则不变；本轮验证另行记录。通用获取与跨平台阅读尚未实测，路由不提前拆分。

[视频模块](../../modules/video/) · [公共能力](../../core/) · [历史路径映射](../history/PATH_MIGRATION.md) · [V0.1 历史方案](INFO_STATION_V0.1.md)
