# 公共清理

[expire_artifacts.py](expire_artifacts.py) 从原正式工作流原样提取，使用 GH_TOKEN、GITHUB_REPOSITORY、GITHUB_RUN_ID。三类正式产物均保留 1 天、400 MiB 压力阈值及原删除优先级，排除当前运行。由有 actions:write 权限的工作流调用；不在本地直接执行真实删除。
