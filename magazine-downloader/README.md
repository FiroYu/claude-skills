# magazine-downloader · 外刊杂志下载器

从经过验证的 GitHub 开源仓库批量下载英文外刊（经济学人 / 纽约客 / 时代周刊 / 大西洋月刊 / 连线），按 `<输出目录>/<杂志>/<年份>/` 归类，并对每个文件做广告植入扫描。

## 背景

GitHub 上的外刊仓库良莠不齐：最热门的聚合仓库会在杂志文件里插入自家 App 的广告页。本 skill 内置了一份 2026-12 实测验证的**干净来源注册表**和一份**禁用清单**（含封禁原因），下载后强制全量扫描，保证入库文件无广告。

## 使用

对 Claude/ZCode 说：

- 「下载 2026 年的经济学人和纽约客到 D 盘」
- 「帮我把外刊库更新到最新一期」
- 「我想要纯净无广告的时代周刊」

或直接调用 `/magazine-downloader 2026 经济学人 纽约客`。

流程：`build_manifest.py`（GitHub API 聚合清单，支持断点）→ `download_curl.sh`（4 并发 curl，实测 15MB/s）→ `scan_ads.py`（EPUB 全内页 + PDF 前12页，30+ 广告关键词）→ 生成来源说明。

**默认只保留 EPUB**（电纸书阅读最优：重排版、调字号、查词）。需要平板看原版杂志版式时加 `--formats pdf`。

## 来源状态（2026-12-12 实测）

| 杂志 | 来源仓库 | 状态 |
| --- | --- | --- |
| 经济学人 | emagzines(停更) → [Monkfishare/The_Economist](https://github.com/Monkfishare/The_Economist) | ✅ 全年50期 + 年度特刊 |
| 纽约客 | emagzines → [advancejar](https://github.com/advancejar/NewYorker2026)(已转公众号) → [Monkfishare/New_Yorker](https://github.com/Monkfishare/New_Yorker) → awesome 兜底 | ✅ 全年50期 |
| 时代周刊 | emagzines ↔ [Monkfishare/TIME_magazine](https://github.com/Monkfishare/TIME_magazine) | ✅ 21期互备 |
| 大西洋月刊 | [Monkfishare/The_Atlantic](https://github.com/Monkfishare/The_Atlantic) | ✅ 全年12期 |
| 科学美国人 | [Monkfishare/Scientific_American](https://github.com/Monkfishare/Scientific_American) | ✅ 11期 |
| 连线 | [awesome-english-ebooks](https://github.com/hehonghui/awesome-english-ebooks) | ✅ 全年12期；⚠️ 该仓库经济学人文件**有广告页已禁用** |

其他杂志（华尔街日报、新科学家、彭博等）无 GitHub 直链源，替代渠道见 [references/其他外刊渠道.md](references/其他外刊渠道.md)。

## 安装

把本文件夹复制到 Claude Code / ZCode 的 skills 目录（如 `~/.agents/skills/`）即可。依赖：`gh` CLI 已登录、`curl`、Python（`pypdf` 用于 PDF 扫描）。

## 来源失效怎么办

来源注册表写在 [sources.json](sources.json)，失效时按 SKILL.md 的「来源失效排查」流程重新找源、抽样扫描后更新，并欢迎提 PR 同步。
