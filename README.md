# 公众号整理 Skill · wechat-article-catalog

当前封装版本：**0.2.0**。

在 Mac 上输入公众号名单、开始日和结束日，直接得到每个公众号的一张三列表：**文章标题、发布时间、文章链接**。

本 Skill 的 Python 脚本完成日期筛选和表格导出。外部“公众号文章下载器”用于连接微信及识别账号；不需要通过它的下载中心下载正文。用户向 AI 助手给出名单和日期后，助手执行本 Skill 并返回 `tables/` 中的 CSV 文件。

**本包是可运行的 Skill 与 Python 客户端，依赖外部 Mac 采集应用。** 已验证离线解析、本机模拟服务联调和有限的真实单号采集；真实采集因限流中断，尚未通过全量验收。不能保证恢复删除、受限或接口未列出的文章。

当前日期参数控制导出范围；采集阶段仍遍历历史列表，长历史可能触发限流。遇到中断会保留已采记录及状态，不能将部分结果标为完整。

## 适用环境

- macOS 14+、Apple Silicon（采集底座的已声明支持范围）。Intel Mac 尚未验证。
- Python 3.10+；本包无需 pip 安装第三方包。
- 本人登录的 Mac 微信，以及 [公众号文章下载器](https://github.com/dingaiminGIT/wechat-article-batch-downloader)。本包不捆绑该软件。
- 支持加载 `SKILL.md` 的 AI 助手，或直接使用命令行。

## 安装 Skill

从 [最新发布版本](https://github.com/kkkk-rapper/wechat-article-catalog/releases/latest) 下载 `wechat-article-catalog.zip`。

仓库已公开，无需登录 GitHub 即可查看说明和下载安装包，也可直接向他人分享仓库或发布页链接。分发的安装包不包含原始名单、采集结果或微信登录态。

解压 `wechat-article-catalog.zip`。将其中完整的 `wechat-article-catalog` 文件夹放入你的 AI 助手使用的 skills 目录，保留 `SKILL.md`、`scripts/`、`references/` 等相对结构。Codex 本地技能通常可放在 `~/.codex/skills/wechat-article-catalog/`；也可直接让助手读取解压目录内的 `SKILL.md`。

## 第一次使用：准备环境和名单

1. 将公众号名单放入当前项目的 `input/`。支持 Word `.docx`、CSV 和 TXT；现有文件可以直接使用，无需手动转换。
2. 登录这台 Mac 上的微信，打开“公众号文章下载器”，完成“连接微信”。首次连接需要使用者在应用界面完成本机证书信任。
3. 在 **Mac 微信内**打开名单中各公众号的一篇文章，让下载器识别账号。已有有效连接的账号无需重复操作；未识别或连接过期时，助手会指出具体账号。
4. 把下面的采集指令交给 AI 助手。由助手检查服务、读取名单、执行脚本并交付 CSV。无需点击下载器中的“下载正文”或操作下载中心。

安装底座与连接的详细说明见 [本机底座说明](references/backend.md)。登录、系统信任或微信要求的人工验证由使用者完成，其余已授权步骤由助手继续执行。

## 日常使用：给出名单和日期

**采集一个日期范围**，可直接复制这句话并改成所需日期：

> 使用 $wechat-article-catalog，读取当前项目 input 中的公众号名单，采集 2026-11-22 至 2026-11-28 的文章。每个公众号输出一份 CSV，只包含文章标题、发布时间、文章链接三列，放入项目 output 下，并逐号说明是否采集完成。

**只采集某一天：**

> 使用 $wechat-article-catalog，采集 input 名单中各公众号在 2026-11-28 当天发布的文章，输出标题、发布时间、文章链接三列表。

**先测试名单中的一个号：**

> 使用 $wechat-article-catalog，只处理名单中的【公众号名称】，采集 2026-11-22 至 2026-11-28 的文章，输出三列表。

将【公众号名称】替换为名单中的实际名称。助手会创建本次任务的单号输入，不改动原名单。

日期使用 `YYYY-MM-DD`，按北京时间解释，包含首尾两天；单日等同于开始日和结束日相同。未提供日期时，助手会询问；不会自行改为“最近几天”。多份名单无法判断时，也会请你指定文件。

## 去哪里看结果

助手会返回可直接打开的 CSV 文件链接。输出位置遵循当前项目约定；没有其他约定时，位于项目的 `output/wechat-article-catalog/` 下。每次采集使用独立运行目录，其中：

```text
本次采集结果/
├── tables/
│   ├── 01_公众号甲_开始日_结束日.csv
│   └── 02_公众号乙_开始日_结束日.csv
├── report.json
├── coverage.csv
└── ...
```

日常看 `tables/` 即可，用 Excel、Numbers 或 WPS 打开。每张表只有三列：

| 文章标题 | 发布时间 | 文章链接 |
| --- | --- | --- |
| 接口返回的文章标题 | 北京时间，带 `+08:00` | 微信文章链接 |

公众号名称和日期写在文件名中。助手同时汇报各号状态；**有表格或有若干条记录，不代表期间所有文章都已采全**。限流、未识别账号、缺字段等会保留在报告中，空表也必须结合状态解释。

## 中断以后怎样继续

保留整个结果目录，包括 `run.json`、`progress.json` 和 `checkpoints/`。登录失效、人工验证或频率限制处理完后，可以说：

> 使用 $wechat-article-catalog，继续上次保存在【结果目录】的采集任务，沿用原名单和日期，保留已有文章并去重。

助手会检查参数并使用 `--resume`。频率限制尚未解除时停止请求，不连续重试。更改名单或日期应新建任务。采集结束后，从下载器菜单退出应用，恢复连接前的网络代理设置。

## 命令行用法（不使用 AI 助手时）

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
| `tables/*.csv` | **主要交付文件**；每个公众号一份，只有文章标题、发布时间、文章链接三列；公众号和日期标在文件名中 |
| `articles.csv` | 可选跨号合并表，包含公众号名称；UTF-8 BOM |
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
