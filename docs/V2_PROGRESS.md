# V2 进度

[云端回归](https://github.com/longwofeng/video-fetcher/actions/runs/52014800543)通过：合成竖屏四种布局、时间起点与页数、英文 HELLO 去重、SenseVoice 自带中文样本。手动增强入口 e1b381f 已接入，默认关闭。尚未验证正式手动入口真实视频、中文 OCR、无声和混合场景、完整成本。当前连接器无 dispatch 操作。OCR 仅合并整帧相邻相同文字；ASR 为粗分段。详见 README 和 [架构](ENHANCED_READING.md)。