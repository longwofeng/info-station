# 文章阅读

公众号公开文章已完成真实图文纵切。修改 requests/article.json：`{"url":"https://mp.weixin.qq.com/s/...","images":true}`，提交 main 后触发 Article Fetcher。images 默认 false，仅保存正文和图片地址；true 按顺序下载支持的微信 CDN 图片。相同请求可增加 request_id 触发新提交。产物 article-review 保留一天，包含 article.md、article.json、images.json、trace.json、raw.html 和可选 images/。公开仓库不要提交私人链接或凭据。

实际业务入口 workflow.py；providers/wechat/reader.py 为可修改继承版本，third_party 原始源码保留。图片失败不阻断正文，查看 images.json。单图 8 MiB、总图 32 MiB、最多前40个图片位置，拒绝非受信 CDN 和重定向。公共清理已接入。

[实验回执](../../docs/modules/article/ARTICLE_FETCHER_01.md)
