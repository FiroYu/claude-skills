# -*- coding: utf-8 -*-
"""按 sources.json 生成下载清单: url<TAB>目标路径<TAB>预期字节

用法:
  py -I build_manifest.py [--year 2026] [--root "D:\\外刊"] [--only 经济学人,纽约客]
                          [--formats epub] [--out manifest.tsv]
依赖: gh CLI 已登录 (用 gh api 查询 Releases/Contents, 无需处理分页和鉴权)
"""
import argparse, io, json, os, subprocess, sys
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))          # scripts/
SKILL_ROOT = os.path.dirname(HERE)                          # skill 根目录
DEFAULT_OUT = os.path.join(os.environ.get("TEMP", "/tmp"), "magazine_manifest.tsv")

def gh_json(endpoint):
    r = subprocess.run(["gh", "api", endpoint], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {endpoint}: {r.stderr.decode('utf-8', 'ignore')[:200]}")
    return json.loads(r.stdout.decode("utf-8"))

def gh_json_paginated(endpoint):
    r = subprocess.run(["gh", "api", endpoint, "--paginate"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {endpoint}: {r.stderr.decode('utf-8', 'ignore')[:200]}")
    # --paginate 输出为多个 JSON 数组拼接, 需手工拆分
    raw = r.stdout.decode("utf-8")
    items = []
    dec = json.JSONDecoder()
    idx = 0
    while idx < len(raw):
        raw_ = raw[idx:].lstrip()
        if not raw_:
            break
        obj, off = dec.raw_decode(raw_)
        items.extend(obj)
        idx = len(raw) - len(raw_) + off
    return items

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", default=str(__import__("datetime").date.today().year))
    ap.add_argument("--root", default=r"D:\外刊")
    ap.add_argument("--only", default="", help="逗号分隔, 只抓这些杂志")
    ap.add_argument("--formats", default="epub",
                    help="逗号分隔, 要抓的格式; 默认 epub(电纸书阅读最优), 需要原版排版用 --formats epub,pdf")
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args()
    want_formats = {x.strip().lower() for x in a.formats.split(",") if x.strip()}

    cfg = json.load(open(os.path.join(SKILL_ROOT, "sources.json"), encoding="utf-8"))
    wanted = set(a.only.split(",")) if a.only else None
    rows = []  # (url, dest, size)
    stat = defaultdict(lambda: defaultdict(set))

    def add(mag, date_iso, ext, url, size=0):
        dest = os.path.join(a.root, mag, a.year, f"{mag}_{date_iso}.{ext}")
        if any(r[1] == dest for r in rows):
            return  # 同一期已被其他来源覆盖, 跳过
        rows.append((url, dest, size))
        stat[mag][ext].add(date_iso)

    # ---- emagzines (Release assets) ----
    prefixes = {m: c.get("emagzines_prefix") for m, c in cfg["magazines"].items()
                if c.get("emagzines_prefix") and (not wanted or m in wanted)}
    emag_dates = {}  # (mag, yyyymmdd) -> True
    if prefixes:
        rels = gh_json_paginated(f"repos/{cfg['emagzines_repo']}/releases?per_page=100")
        for r in rels:
            tag = r["tag_name"]
            for mag, pre in prefixes.items():
                if tag.startswith(f"{pre}-{a.year}"):
                    ymd = tag[len(pre) + 1:]
                    if not (len(ymd) == 8 and ymd.isdigit()):
                        continue
                    isod = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
                    emag_dates[(mag, ymd)] = True
                    for asset in r["assets"]:
                        ext = asset["name"].rsplit(".", 1)[-1].lower()
                        if ext in c_formats(cfg, mag, "emagzines_formats") and ext in want_formats:
                            add(mag, isod, ext, asset["browser_download_url"], asset["size"])

    # ---- fill_repos (advancejar 等, 补缺) ----
    for mag, c in cfg["magazines"].items():
        if wanted and mag not in wanted:
            continue
        for fr in c.get("fill_repos", []):
            try:
                items = gh_json(f"repos/{fr['repo']}/contents")
            except RuntimeError as e:
                print(f"[warn] 跳过 {fr['repo']}: {e}")
                continue
            for it in items:
                name = it.get("name", "")
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                if ext not in fr.get("formats", ["epub"]) or ext not in want_formats:
                    continue
                ymd = "".join(ch for ch in name if ch.isdigit())[:8]
                if not ymd or not ymd.startswith(a.year):
                    continue
                if (mag, ymd) in emag_dates:
                    continue
                isod = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
                url = f"https://raw.githubusercontent.com/{fr['repo']}/{fr['branch']}/{name}"
                add(mag, isod, "epub", url, 0)

    # ---- awesome 仓库目录型 (大西洋月刊/连线) ----
    for mag, c in cfg["magazines"].items():
        d = c.get("awesome_dir")
        if not d or (wanted and mag not in wanted):
            continue
        try:
            issues = gh_json(f"repos/{cfg['awesome_repo']}/contents/{d}")
        except RuntimeError as e:
            print(f"[warn] 跳过 {d}: {e}")
            continue
        fmts = c.get("awesome_formats", ["epub"])
        fmts = [f for f in fmts if f in want_formats]
        for it in issues:
            name = it.get("name", "")
            if it.get("type") != "dir" or not name.startswith(f"{a.year}."):
                continue
            try:
                files = gh_json(f"repos/{cfg['awesome_repo']}/contents/{d}/{name}")
            except RuntimeError:
                continue
            for f in files:
                fname = f.get("name", "")
                ext = fname.rsplit(".", 1)[-1].lower()
                if ext not in fmts:
                    continue
                url = (f"https://raw.githubusercontent.com/{cfg['awesome_repo']}/"
                       f"{cfg['awesome_branch']}/{d}/{name}/{fname}")
                isod = name.replace(".", "-")
                add(mag, isod, ext, url, f.get("size", 0))

    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        for url, dest, size in rows:
            fh.write(f"{url}\t{dest}\t{size}\n")

    print(f"清单: {a.out}  共 {len(rows)} 个文件")
    for mag in sorted(stat):
        parts = []
        total_dates = set()
        for ext, dates in sorted(stat[mag].items()):
            parts.append(f"{ext}:{len(dates)}期")
            total_dates |= dates
        rng = f"{min(total_dates)} → {max(total_dates)}" if total_dates else "-"
        print(f"  {mag}: {'+'.join(parts)}  ({rng})")

def c_formats(cfg, mag, key):
    return cfg["magazines"][mag].get(key, [])

if __name__ == "__main__":
    main()
