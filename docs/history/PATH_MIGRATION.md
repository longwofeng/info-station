# 架构迁移路径说明

2026-12-27：仓库 video-fetcher 更名 info-station。旧 scripts/ 已删除。原 scripts/bilibili_*.py 和 test_bilibili_share_resolve.py → modules/video/providers/bilibili/；reuse.py、reuse_tracks.py → core/storage/；其余原 Python 文件 → modules/video/reading/。历史实验命令保留当时路径，不代表当前可执行入口。历史提交及 Actions ID 不变。
