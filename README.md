# 视频驿站（video-fetcher）

一个基于 **GitHub Actions + yt-dlp + FFmpeg** 的轻量视频获取工具。提供视频链接，由 GitHub Actions 临时运行下载任务，生成 MP4 文件，供用户下载或后续 AI 视频分析实验使用。

> 当前处于 **V0.1 实验阶段**。已经验证：GitHub Actions 可以获取公开 MP4 样片并提交到仓库；GitHub 连接可以以 Base64 形式读取该文件。**尚未验证 AI 能直接观看视频画面、听取声音。**

## 怎么使用？

1. 打开仓库上方的 [Actions 页面](../../actions)。
2. 左侧选择 **Video Fetcher**。
3. 点击 **Run workflow**，在 `video_url` 中填写视频链接，点击绿色的 **Run workflow**。
4. 等待任务完成，进入对应的运行记录，在 **Artifacts** 区域下载 `fetched-video` 压缩包，解压后即可得到 MP4。

下载过程会调用现成的 [AnimMouse/setup-yt-dlp](https://github.com/AnimMouse/setup-yt-dlp) 安装 yt-dlp / FFmpeg，并使用 GitHub 官方 [upload-artifact](https://github.com/actions/upload-artifact) 保存运行产物。

**注意：** 仓库是公开的，Actions 运行记录及输入链接可能被其他人看到。请只使用允许公开的测试链接，不要填写私人链接、Cookie 或密钥。

## 当前有哪些文件？

| 路径 | 作用 |
| --- | --- |
| `.github/workflows/video-fetcher.yml` | 正式下载实验：输入链接、下载 MP4、上传 Artifact |
| `.github/workflows/mp4-read-test.yml` | 首次样片测试工作流；用于验证 GitHub 下载与回读 |
| `samples/read-test.mp4` | 已经成功提交的公开测试样片 |

## 当前进度

- [x] GitHub Actions 自动运行并下载公开 MP4 样片
- [x] 样片提交到仓库并由 GitHub 连接读取原始 Base64
- [ ] 使用真实视频网站链接验证 Video Fetcher 下载工作流
- [ ] 验证 AI 能否读取视频画面和声音
- [ ] 整理给其他 AI Agent 和普通用户复用的接口

## 项目原则

优先复用现成开源组件，**先跑通真实链路，再逐步优化**；不提前引入复杂架构。请遵守视频来源网站的使用规则和内容授权要求。

## 许可证

本仓库使用 [MIT License](LICENSE)。第三方工具与组件遵循各自的许可证。
