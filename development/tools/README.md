# 网关联调

[联调工作流](../../.github/workflows/gateway-check.yml) 调用 [live.py](live.py)，在本地回环地址启动临时网关并向 GitHub 派发实际任务。会消耗工作流资源。

仅做离线回归时，从仓库根目录运行 `python -m unittest discover -s gateway`。参见[测试入口](../../tests/)。


## P1-C05 真实客户端纵切

- [p1_c05_live_check.py](p1_c05_live_check.py) 通过真实 HTTP/MCP 客户端连接隔离的本机网关，使用作业内临时生成的两把个人密钥、一把共享组密钥和独立管理员密钥；只处理仓库中已有的公开测试素材。
- [.github/workflows/p1-c05-validation.yml](../../.github/workflows/p1-c05-validation.yml) 为显式手动工作流。它会派发真实 GitHub Actions 视频/文章工作流并读取 Artifact，耗时较长且会消耗 Actions 资源；不要把生产密钥或私人链接放入输入。
- [p1_c05_reconcile.py](p1_c05_reconcile.py) 对已完成的 C05 真实 run/artifact 做身份、权限、额度和账本核对，不重新派发或下载源媒体。
- C05 的完整结论和限制见 [P1-C05 回执](../reports/P1-C05.md)。
