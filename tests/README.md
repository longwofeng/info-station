# 测试入口

在仓库根目录运行离线测试，测试文件随所属模块保留。

- 网关　`python -m unittest discover -s gateway`
- 文章　`python -m unittest discover -s modules/article`
- 短链　`python -m unittest discover -s modules/video/providers/bilibili`

[视频阅读回归](../.github/workflows/v2-check.yml) · [真实网关联调](../development/tools/)
