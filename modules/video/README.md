# 视频模块

统一视频阅读模块，平台获取与通用阅读分离。

| 子目录 | 职责 | 状态 |
| --- | --- | --- |
| [providers/bilibili](providers/bilibili/) | B站链接、下载、原生字幕 | 已有实测，源码已迁入 |
| [providers/generic](providers/generic/) | 通用获取工具复用 | 待跨平台验证 |
| [reading](reading/) | 抽帧、OCR、ASR、时间轴、L1/L2/L3 | B站已有实测，跨平台待验证 |

平台获取输出视频文件及可用元数据、封面、原生字幕，供统一阅读链使用。当前不承诺其他平台可用。新平台按实际需求建立专用适配，不复制整套阅读链。

源码已迁入 providers/bilibili 与 reading；[工作流](../../.github/workflows/)入口保持原路径。参见[视频研发资料](../../development/research/modules/video/)。
