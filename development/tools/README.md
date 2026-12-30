# 网关联调

[联调工作流](../../.github/workflows/gateway-check.yml) 调用 [live.py](live.py)，在本地回环地址启动临时网关并向 GitHub 派发实际任务。会消耗工作流资源。

仅做离线回归时，从仓库根目录运行 `python -m unittest discover -s gateway`。参见[测试入口](../../tests/)。
