# 第三方来源与依赖

本包的 Python 包装脚本独立编写，使用 Python 标准库。包内未复制或捆绑外部采集应用的源码、可执行文件、证书或凭据。

## 外部运行依赖

- 项目：[dingaiminGIT/wechat-article-batch-downloader](https://github.com/dingaiminGIT/wechat-article-batch-downloader)
- 核查提交：`b723c353c82a946f5a4254d11067fdb1ae7ede25`
- 用途：Mac 微信会话连接、公众号识别、历史列表的本机接口。
- [许可证原文](https://github.com/dingaiminGIT/wechat-article-batch-downloader/blob/b723c353c82a946f5a4254d11067fdb1ae7ede25/LICENSE)：Commons Clause + MIT；原声明为 Copyright (c) 2025 ltaoo，基于 wx_channels_download。

上游明确附加销售限制，不能因为它同时包含 MIT 文本，就认为整个依赖可不受限制地收费销售。将包装层与底座分开分发也不自动解决基于该功能收费的许可问题。需要收费产品或服务时先向权利人取得适用授权，或改用经确认适合该用途的技术路线。

本包 MIT 许可证只覆盖本包自行编写的文件，不授予任何第三方软件、微信公众号文章、商标、图片或数据的权利。

## 协议与方案参考

- [本机 API 路由](https://github.com/dingaiminGIT/wechat-article-batch-downloader/blob/b723c353c82a946f5a4254d11067fdb1ae7ede25/mp_article_downloader_src/internal/api/routes.go)
- [文章列表客户端](https://github.com/dingaiminGIT/wechat-article-batch-downloader/blob/b723c353c82a946f5a4254d11067fdb1ae7ede25/mp_article_downloader_src/internal/officialaccount/client.go)
- [消息结构](https://github.com/dingaiminGIT/wechat-article-batch-downloader/blob/b723c353c82a946f5a4254d11067fdb1ae7ede25/mp_article_downloader_src/internal/officialaccount/util.go)
- [wechat-article-exporter 停止维护说明](https://github.com/wechat-article/wechat-article-exporter/issues/200)：用于排除旧后台历史同步路线。

这些来源用于核对接口结构与选型，不代表上游作者参与、认可或验证了本包装层。
