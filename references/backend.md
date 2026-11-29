# Mac 本机采集底座

## 安装与连接

外部项目：[dingaiminGIT/wechat-article-batch-downloader](https://github.com/dingaiminGIT/wechat-article-batch-downloader)。本客户端核对的源码提交为 `b723c353c82a946f5a4254d11067fdb1ae7ede25`（2026-09-19），调研日 2026-11-29。实际发布包或未来版本可能不同，`doctor` 只检查服务可访问，不能证明历史接口与微信版本兼容。

1. 从项目的 [Releases](https://github.com/dingaiminGIT/wechat-article-batch-downloader/releases) 获取 macOS Apple Silicon 应用。先阅读其安装与许可说明，核对所用版本；本包不下载或自动执行它。
2. 启动应用并按原生界面完成“连接微信”。首次使用涉及本机生成的 HTTPS 证书信任与代理设置。由用户在系统/应用界面中完成，包装脚本不执行 `sudo`、`security`、`networksetup` 或关闭系统安全保护的命令。
3. 登录 Mac 微信，打开名单中每个公众号的一篇文章，等待采集应用识别账号。需要逐号确认名称；名称不能替代真实账号身份。重新打开文章也用于更新过期的本地会话。
4. 运行 `python3 scripts/wechat_catalog.py doctor`。原生应用 API 常为 `http://127.0.0.1:2132`，旧命令行入口常为 2122；以使用者实际配置为准。
5. 执行 `resolve` 核对所有账号，再先试采一个账号。对照原生历史列表验证头条、副文、首尾日期和数量；通过后再扩展名单。
6. 结束后通过采集应用正常断开或退出，确认恢复此前的网络代理；恢复操作由底座负责，不由本包猜测原配置。

采集应用有自己的会话缓存，可能保存 key/pass_ticket 等临时凭证。不要将这些缓存、日志、证书或私钥复制进本 Skill 或发给别人。本客户端只保存经过字段白名单处理的元数据。

## API 契约

只使用本机 GET 接口，不调用底座的正文下载、删除、远端同步、发消息功能。

| 路径 | 参数 | 已核查结构 |
| --- | --- | --- |
| `/api/status` | 无 | `{code:0,data:{version:...}}` |
| `/api/mp/list` | `page`、`page_size`（200） | `data.list`、`total`；只保留名称、biz、有效性字段 |
| `/api/mp/msg/list` | `biz`、`offset` | `data.general_msg_list` JSON 字符串；包含消息与多篇图文；`next_offset` |
| `/api/mp/article/list` | `biz`、`from_article_id` | `data.articles`；字段 title/url/publish_time/mid/__biz；尾条 mid 为续页游标 |

外层 `code` 和内层 `ret` 都要检查。旧接口 `can_msg_continue` 可能不可靠，以实际偏移前进和有效空页核验；新接口不能使用 `max_article_id` 代替尾条 `mid`。更改底座后应重新做试采，不能根据 HTTP 200 推断业务成功。

自动模式从旧列表开始，仅对空首屏、结构不兼容或端点不支持尝试作者列表。明确的认证、验证和限流错误停止任务；不会回退为“只拿最新一篇”。手动 `--mode author` 或 `--mode legacy` 用于已核验的入口。

需要本地 API 令牌时，将其设置在运行脚本的进程环境 `WECHAT_CATALOG_TOKEN` 中。本包不扫描浏览器、钥匙串、微信数据库或底座会话缓存，不打印完整接口请求 URL。

## 常见情况

- `service_unavailable`：应用未启动、端口不正确、网络权限未开放或本机服务不可达；不意味着公众号没有文章。
- `unresolved`：在微信打开该号文章，检查应用是否识别；也可在名单中明确填写已核实的 biz。
- `ambiguous`：名称对应多个账号，用公众号真实身份区分后填写 biz。
- `backend_error`：底座未返回可用列表；先检查其界面和版本，不要连续重试。
- `auth_required` / `verification_required`：在官方微信或底座中完成人工操作，再用原命令加 `--resume`。
- 意外断电留下 `.collect.lock`：先确认没有其他采集进程，再手动移除该结果目录中的锁文件；不能盲目解锁正在运行的任务。
