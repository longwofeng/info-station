# 外部接入 V0.1 联调记录 · 2026-12-29

[联调 52529031230](https://github.com/longwofeng/info-station/actions/runs/52529031230) 两项均成功。版本 0ed2615，在 Actions 运行器内通过回环 HTTP 调用 MCP，真实分派 main 工作流，下载解压并读取产物，重复请求沿用任务号。

- [公众号](https://github.com/longwofeng/info-station/actions/runs/52529095396) 下载配图 26/26，MCP overview 读回 article.json、article.md，read 单读正文。未在本轮逐张读取文章图片。
- [L1](https://github.com/longwofeng/info-station/actions/runs/52529059566) 收到 7 张图片、视频元数据和中文 SRT。
- [L3](https://github.com/longwofeng/info-station/actions/runs/52529336511) 复用上一条视频及字幕，1–4 秒得到 3 帧、1 段、319899 字节拼图，MCP 读回增强索引并按时间列目录。恢复步骤安装浏览器依赖时 Ubuntu 镜像下载字体耗时数分钟。复用没有消除环境准备成本。

df33147 增加签名任务号恢复和部署配置，本地 3 组回归通过。联调前的旧编号不支持重启恢复。L2、OCR、语音转录透传原工作流，本轮未逐项实跑。下方为后续公网验收。

## Render HTTPS 验收

免费实例 https://info-station-gateway.onrender.com 已上线。4a7aec9 在服务内使用临时随机密钥经公网域名回访，错误密钥 401，MCP 发现 5 个工具。API 触发 [L2 任务](https://github.com/longwofeng/info-station/actions/runs/52545627956)，fetch、cleanup 成功。检查 827 帧，选取 49 帧，7 段。MCP 返回 7 张图片、元数据和增强索引，按时间列出素材并读取 enhanced/board-000.jpg 为 image，重复提交沿用同一任务。此轮没有返回 SRT。未验证第三方客户端兼容性。

恢复正常启动版本 2ff8608，Render 显示 Live，重新访问 /health 返回 ok。部署和密钥管理见 [使用说明](../../docs/deployment/)。请勿公开访问密钥。
