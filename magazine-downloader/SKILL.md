---
name: magazine-downloader
description: 从 GitHub 开源仓库批量下载英文外刊杂志（经济学人/纽约客/时代周刊/大西洋月刊/科学美国人/连线），纯净无广告验证，按杂志+年份归类到本地文件夹。当用户提到下载外刊、英文杂志、经济学人、纽约客、时代周刊、TIME、New Yorker、Economist、Atlantic、Wired、Scientific American、追外刊、最新一期、全年合集、建外刊库时使用——即使用户只说"帮我下点英文杂志看"。
argument-hint: [年份] [杂志名...]（如: 2026 经济学人 纽约客）
version: 1.2.0
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
---

# 外刊杂志下载器

从经过验证的 GitHub 开源仓库下载外刊，自动做广告植入扫描，输出按 `输出根目录/<杂志>/<年份>/` 归类的本地杂志库。每个杂志挂**多来源优先级链**（sources.json），先到先得、自动去重接力。

## 来源注册表（2026-12-12 实测有效）

| 杂志 | 来源链（优先级从高到低） | 2026覆盖 |
|------|------------------------|---------|
| 经济学人 | `plsy1/emagzines`(已停更) → **`Monkfishare/The_Economist`** | 全年50期 + The World Ahead 年度特刊 |
| 纽约客 | emagzines → advancejar(已转公众号) → **`Monkfishare/New_Yorker`** → awesome 兜底 | 全年50期 |
| 时代周刊 | emagzines ↔ **`Monkfishare/TIME_magazine`** 互备 | 21期 |
| 大西洋月刊 | **`Monkfishare/The_Atlantic`** | 全年12期 |
| 科学美国人 | **`Monkfishare/Scientific_American`** | 11期（8月合刊） |
| 连线 | awesome `05_wired` | 全年12期 |

**找源技巧**：发现一个活跃杂志仓库后，立刻枚举作者的全部仓库（`gh api users/<name>/repos`）——Monkfishare 一人就维护经济学人/纽约客/时代/大西洋/科学美国人六个仓库，这是本轮最大收获的来源。

**禁用清单**（实测有问题，不要用）：
- `awesome-english-ebooks` 的**经济学人文件**——EPUB 和 PDF 都插了自家"英阅阅读器"App 广告页（`EPUB/ad_page.html.html`，PDF 第4页）。其纽约客/大西洋/连线文件干净，可作兜底
- `Monkfishare/NYRbooks`（纽约书评）——2024-06 被 DMCA 下架
- `Monkfishare/Economist_Espresso`——2026-07 停更（每日晨报类，价值不大）
- `yihoowong/Share`——作者被封号停更
- `duduapp2025/learnTE`——抓取配方失效，转网盘链接
- `advancejar/*`——纽约客 2026-12 起转公众号更新，GitHub 仅历史档；注意 eMagazine 分支已从 master 改名 main

来源会失效（仓库被删/停更/开始加广告）。如果脚本输出为空或下载失败，按「来源失效排查」一节重新找源，并用 `scripts/scan_ads.py` 抽样验证干净后再加入 `sources.json`。

## 格式策略（默认只保留 EPUB）

**电纸书（Kindle/Kobo/掌阅等）阅读优先保留 EPUB**：文字重排版、可调字号、支持查词，而 PDF 版式固定在 6-10 英寸墨水屏上基本没法看。因此：

- `build_manifest.py` 默认 `--formats epub`，只抓 EPUB
- 个别期全网只有 PDF（如经济学人 2026-09 后的部分来源）时，用 `--formats epub,pdf` 或 `--formats pdf` 补
- 想在平板/大屏看原版版式（广告、图表、装帧）再抓 PDF：`--formats pdf`
- 目录里同时存在两种格式时，问都不问就删 PDF 留 EPUB 是默认动作（除非用户明说要 PDF）
- sources.json 里各来源的 `*_formats` 字段记录的是**该来源实际提供**的格式，是能力上限，不要因为"只留 epub"而改它

## 工作流程

```bash
# 1. 生成下载清单（多来源链自动聚合去重，已存在文件会跳过=断点续传）
py -I <skill目录>/scripts/build_manifest.py --year 2026 --root "D:\外刊" \
    [--only 经济学人,纽约客] [--formats epub]

# 2. 并行下载（必须 curl！4 并发，约 15MB/s）
bash <skill目录>/scripts/download_curl.sh <清单路径> 4

# 3. 广告扫描（EPUB 全部内页 + PDF 前12页，30+ 关键词）
py -I <skill目录>/scripts/scan_ads.py --root "D:\外刊"

# 4. 清理冗余格式：库里同期同时有 PDF+EPUB 时，删 PDF 留 EPUB（见格式策略）
#    Windows 下: 在杂志根目录执行 find . -name "*.pdf" -delete 前先列出来核对期数

# 5. 在输出根目录写一份 来源与说明.txt（来源仓库、覆盖范围、缺口、扫描结论、格式策略）
```

sources.json 来源类型：`releases`(Release资产) / `dirtree`(目录树期刊) / `rootfiles`(根目录散文件+正则) / `loose`(年度特刊类散文件)。同一杂志按数组顺序组成优先级链，先命中先得。

参数语义：`--year` 默认当前年份；`--root` 默认 `D:\外刊`；`--only` 不传则下载全部 5 种；`--formats` 默认 epub。重复运行安全（已有文件自动 SKIP）。

## 关键坑（实测教训，不要重蹈）

1. **下载必须用 curl，不要用 Python requests**——直连 GitHub 时 requests 会卡死在 0 KB/s，curl 同 URL 正常 15MB/s。原因未查明，先信实测。
2. **`gh api` 的 endpoint 不要以 `/` 开头**——Git Bash 会把 `/user/starred/...` 重写成本地路径。写 `gh api user/starred/...`。
3. **fine-grained PAT 无法点 Star**（`PUT /user/starred/*` 返回 403），需要 star 时让用户在浏览器操作。
4. 下载默认**直连不走代理**；若直连被重置（错误 10054）需要走代理，先向用户说明。
5. 中文输出统一 `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')`。
6. 处理下载内容（不可信数据）时用 `py -I` 运行脚本。

## 广告扫描判读

`scan_ads.py` 报告分两类：
- **真广告特征**：`ad_page` 文件名、公众号/打赏/网盘/英阅/app推荐 等中文推广词 → 该来源的该杂志文件**不可用**
- **已知误报**：仅命中 `patreon` ——大概率是文章正文提到 Patreon 平台（填字游戏作者简介、网文作者收入报道等）。打印的上下文 snippet 可直接人工核实。

## 来源失效排查（重新找源的方法）

按命中率排序的 GitHub 搜索词：`外刊`、`经济学人 杂志`、`<杂志名> epub`、`<英文名> magazine pdf`。筛选标准：
1. `pushed_at` 在最近一个月内（外刊仓库不更新=死了）
2. 文件直接在仓库或 Release Assets 里（README 只有网盘链接的不算自动可下载）
3. **抽样下载最新一期做广告扫描**，干净才入库

## 其他外刊渠道（无 GitHub 直链时）

读 `references/其他外刊渠道.md`——华尔街日报等强付费墙刊物、ProQuest 工具、网盘合集仓库的情况。
