# 公众号整理 Skill · wechat-article-catalog

在 Mac 上按公众号名单与日期范围整理文章标题、发布时间、链接，并生成逐公众号采集覆盖报告。

**本包是可运行的 Skill 与 Python 客户端，依赖外部 Mac 采集应用。** 已验证离线解析与本机模拟服务联调；尚未完成真实微信账号采集验收。不能保证恢复删除、受限或接口未列出的文章。

## 适用环境

- macOS 14+、Apple Silicon（采集底座的已声明支持范围）。Intel Mac 尚未验证。
- Python 3.10+；本包无需 pip 安装第三方包。
- 本人登录的 Mac 微信，以及 [公众号文章下载器](https://github.com/dingaiminGIT/wechat-article-batch-downloader)。本包不捆绑该软件。
- 支持加载 `SKILL.md` 的 AI 助手，或直接使用命令行。

## 安装 Skill

解压 `wechat-article-catalog.zip`。将其中完整的 `wechat-article-catalog` 文件夹放入你的 AI 助手使用的 skills 目录，保留 `SKILL.md`、`scripts/`、`references/` 等相对结构。Codex 本地技能通常可放在 `~/.codex/skills/wechat-article-catalog/`；也可直接让助手读取解压目录内的 `SKILL.md`。

示例调用：

> 使用 $wechat-article-catalog，读取我提供的公众号名单，采集 2026-11-01 至 2026-11-15 的文章标题、发布时间和链接，并给出逐号覆盖报告。

采集底座的安装、初次本机证书和代理交互，以及识别公众号的步骤见 [本机底座说明](references/backend.md)。无需下载正文或图片。

## 命令行使用

在本包目录执行。下面日期是示例，请替换为实际期间。

```sh
python3 scripts/wechat_catalog.py doctor

# 直接读 DOCX；CSV 和 TXT 同样支持。
python3 scripts/wechat_catalog.py prepare \
  --accounts "/绝对路径/公众号list.docx" --out "/绝对路径/accounts.csv"

# 核对名称与底座已识别的真实公众号，输出绑定结果。
python3 scripts/wechat_catalog.py resolve \
  --accounts "/绝对路径/accounts.csv" --out "/绝对路径/accounts.resolved.csv"

# 也可直接将原始 DOCX 作为 --accounts 输入。
python3 scripts/wechat_catalog.py collect \
  --accounts "/绝对路径/accounts.resolved.csv" \
  --start 2026-11-01 --end 2026-11-15 \
  --out "/绝对路径/wechat-results/2026-11"
```

服务端口可通过 `--base-url http://127.0.0.1:2132` 指定。默认尝试 2132 和 2122，拒绝远端地址及 HTTP 跳转。访问令牌如有需要，通过本地环境变量 `WECHAT_CATALOG_TOKEN` 配置；不要保存到 Skill 文件或提交 GitHub。

重复运行时使用新结果目录；中断续采使用原命令加 `--resume`。名单、日期、模式和显式服务地址须一致。续采从第一页重扫、合并并重新核验，以避免新增文章改变偏移而漏采；它会重复请求已采页面，但不会重复导出同一篇文章。不要同时对一个结果目录运行两个任务。

默认每次列表请求间隔 3 秒，保护上限 2000 页；可通过 `--interval`、`--max-pages` 配置。上限不是完整性标准：达到上限会标为未完成。`--interval 0` 仅适合本机模拟测试，不建议用于微信采集。

## 名单格式

| 格式 | 约定 |
| --- | --- |
| DOCX | 表格包含“名称”或“公众号名称”等表头；支持“序号、名称”两列表。无表格时每个普通段落为一个名称 |
| CSV | UTF-8；必需 `name` 或“公众号名称”列，可选 `biz` 列 |
| TXT | UTF-8；每行一个公众号名，`#` 开头行是备注 |

参见 [示例 CSV](assets/accounts.example.csv)。同名重号不能自动选第一个；明确填写 `biz` 可绑定账号，公众号改名时也可保留输入的显示名。`resolve` 表中的非 `ready` 行必须处理或在覆盖报告中保留未完成状态。

## 输出

| 文件 | 内容 |
| --- | --- |
| `articles.csv` | 公众号名称、文章标题、发布时间、文章链接；UTF-8 BOM |
| `articles.json` | 同一批文章的完整元数据与时间精度 |
| `coverage.csv` | 所有输入账号的状态和数量 |
| `report.json` | 日期、账号覆盖、是否已经结束该日期区间，以及完整性范围 |
| `exceptions.json` | 缺字段、时间不精确或待核验记录 |
| `accounts.resolved.csv` | 本次身份匹配结果 |
| `run.json`、`progress.json`、`checkpoints/` | 参数、整批与逐号进度；保留以便续采 |

日期按北京时间且包含首尾两日。表格中的发布时间带 `+08:00`；来源只有日期时不伪造时分秒，并在覆盖报告标为待复核。CSV 中可能成为公式的标题有前导单引号保护，JSON 保留精确标题。

`complete_visible` 表示通过当前接口可见列表的遍历检查；**不能表述为已证明绝对无遗漏**。仍需对照原生公众号历史列表，详见 [完整性说明](references/completeness.md)。

## 测试与重新打包

```sh
python3 -m unittest discover -s tests -v
python3 scripts/package_skill.py
```

测试使用构造的响应和临时本机 HTTP 服务，不连接微信。打包使用显式文件清单，只生成通用 Skill 文件，不读取名单、运行结果、证书和凭据。ZIP 与 SHA-256 校验文件位于 `dist/`。

当前验证记录见 [验证范围](docs/validation.md)。压缩包中的 `MANIFEST.json` 列出每个交付文件的 SHA-256。

## 许可

本包自行编写的代码与文档采用 [MIT](LICENSE)。外部采集应用的 Commons Clause + MIT 条件独立适用，见 [第三方说明](THIRD_PARTY_NOTICES.md)；不能将整套依赖方案称为不受限制的 MIT 产品。
