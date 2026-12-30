# ARTICLE-FETCHER-01 实验回执

状态：真实图文纵切通过，集中验收部分完成。

源码 8b4fb7c355c3cbcd4added5ed2d5ef16606aec6e。原始 reader blob 883e63e36cdc9ccfc64042cbec9b96f8d0d1476b，许可 blob 02b639587478e6b0f0edf3ebd374eddee59d182d，修改版独立于原始目录。

[首轮](https://github.com/longwofeng/info-station/actions/runs/52078644882) 正文请求成功。[完整图文](https://github.com/longwofeng/info-station/actions/runs/52080357441) 上游自测、4项回归、fetch 与 cleanup 成功。实际下载 artifact 17964257562，3360316 bytes；正文3638字符，HTTP 200，4151ms，7/7图片，全部解码并查看缩略拼图。清理日志 197555541 bytes，未触发压力删除。未验证真实到期删除、压力删除、多篇文章、视频正式回归。短文测试覆盖解析，不是短文真实网络纵切。图片可选关闭已在合成测试验证。文章正文及图片不提交仓库。

## 集中回归补验

- [真实删除](https://github.com/longwofeng/info-station/actions/runs/52081588616)：专用测试产物 17964513882，159 bytes，公共清理实际删除，DELETE_READBACK_PASS。仅测试身份允许提前删除，正常期限不变；自然到期和压力分支未实触发。
- [纯正文](https://github.com/longwofeng/info-station/actions/runs/52081588585)：0/7 图片下载，正文成功。
- [第二篇](https://github.com/longwofeng/info-station/actions/runs/52081692002)：5975字符，16/18 图片；两个官方表情资源域名未支持。补正 80b1473272ee334f1e38746b529ad59d59967617 后 [重测](https://github.com/longwofeng/info-station/actions/runs/52081828834) 18/18，8607904 bytes，实际回读并检查18张图像尺寸。
- [第三篇](https://github.com/longwofeng/info-station/actions/runs/52082039764)：7819字符，16图地址，纯正文，971701 bytes，实际回读。
- [视频回归](https://github.com/longwofeng/info-station/actions/runs/52081697627)：L2 真实视频及音频下载、202条原生字幕、827检查帧/49保留帧/4拼图/7段，review 3119918 bytes，实际读回索引。未重测OCR/ASR或L3。

结论：文章三篇真实纵切、可选图片、真实删除及视频L2回归通过。真实短文、异常网络文章、自然到期与容量压力分支仍未实测；短文解析已有合成测试。三篇均量子位，不代表跨公众号普适性。
