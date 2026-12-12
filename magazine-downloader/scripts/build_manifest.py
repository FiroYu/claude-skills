# -*- coding: utf-8 -*-
"""按 sources.json 生成下载清单: url<TAB>目标路径<TAB>预期字节

来源类型(sources.json 中按优先级排序, 先到先得, 按 dest 路径去重):
  releases  — GitHub Release Assets, {"repo","prefix","formats"}
  dirtree   — 仓库目录树: dir 下为期刊子目录(可带年份层级),
              {"repo","branch","dir","year_nesting","formats"}
  rootfiles — 仓库根目录散文件, {"repo","branch","formats","pattern"(带yyyyMMdd捕获组)}
  loose     — 目录散文件(年度特刊等), {"repo","branch","dir","formats","dest_template"}

用法:
  py -I build_manifest.py [--year 2026] [--root "D:\\外刊"] [--only 经济学人,纽约客]
                          [--formats epub] [--out manifest.tsv]
依赖: gh CLI 已登录
"""
import argparse, io, json, os, re, subprocess, sys
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(os.environ.get("TEMP", "/tmp"), "magazine_manifest.tsv")

def gh_json(endpoint):
    r = subprocess.run(["gh", "api", endpoint], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {endpoint}: {r.stderr.decode('utf-8', 'ignore')[:160]}")
    return json.loads(r.stdout.decode("utf-8"))

def gh_json_paginated(endpoint):
    r = subprocess.run(["gh", "api", endpoint, "--paginate"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {endpoint}: {r.stderr.decode('utf-8', 'ignore')[:160]}")
    raw = r.stdout.decode("utf-8")
    items, dec, idx = [], json.JSONDecoder(), 0
    while idx < len(raw):
        tail = raw[idx:].lstrip()
        if not tail:
            break
        obj, off = dec.raw_decode(tail)
        items.extend(obj)
        idx = len(raw) - len(tail) + off
    return items

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", default=str(__import__("datetime").date.today().year))
    ap.add_argument("--root", default=r"D:\外刊")
    ap.add_argument("--only", default="", help="逗号分隔, 只抓这些杂志")
    ap.add_argument("--formats", default="epub",
                    help="逗号分隔; 默认 epub(电纸书最优), 需原版排版用 --formats epub,pdf")
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args()
    want = {x.strip().lower() for x in a.formats.split(",") if x.strip()}

    cfg = json.load(open(os.path.join(SKILL_ROOT, "sources.json"), encoding="utf-8"))
    wanted = set(a.only.split(",")) if a.only else None
    rows, seen_dest, stat = [], set(), defaultdict(lambda: defaultdict(set))

    def add(mag, date_iso, ext, url, size=0):
        dest = os.path.join(a.root, mag, a.year, f"{mag}_{date_iso}.{ext}")
        if dest in seen_dest:
            return
        seen_dest.add(dest)
        rows.append((url, dest, size))
        stat[mag][ext].add(date_iso)

    def do_releases(mag, src):
        rels = gh_json_paginated(f"repos/{src['repo']}/releases?per_page=100")
        for r in rels:
            tag = r["tag_name"]
            if not tag.startswith(f"{src['prefix']}-{a.year}"):
                continue
            ymd = tag[len(src["prefix"]) + 1:]
            if len(ymd) != 8 or not ymd.isdigit():
                continue
            isod = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
            for asset in r["assets"]:
                ext = asset["name"].rsplit(".", 1)[-1].lower()
                if ext in src.get("formats", ["epub"]) and ext in want:
                    add(mag, isod, ext, asset["browser_download_url"], asset["size"])

    def list_dir(repo, branch, path):
        return gh_json(f"repos/{repo}/contents/{path}?ref={branch}")

    def do_dirtree(mag, src):
        repo, branch, base = src["repo"], src.get("branch", "main"), src["dir"]
        if src.get("year_nesting"):
            years = [e["name"] for e in list_dir(repo, branch, base)
                     if e.get("type") == "dir" and e["name"] == a.year]
            issue_dirs = []
            for y in years:
                issue_dirs += [(e["name"], f"{base}/{y}") for e in list_dir(repo, branch, f"{base}/{y}")
                               if e.get("type") == "dir"]
        else:
            issue_dirs = [(e["name"], base) for e in list_dir(repo, branch, base)
                          if e.get("type") == "dir" and e["name"].startswith(a.year)]
        for issue_name, issue_path in issue_dirs:
            isod = issue_name.replace(".", "-")
            for f in list_dir(repo, branch, f"{issue_path}/{issue_name}"):
                fname, ftype = f.get("name", ""), f.get("type")
                if ftype != "file":
                    continue
                ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
                if ext in src.get("formats", ["epub"]) and ext in want:
                    add(mag, isod, ext, f["download_url"], f.get("size", 0))

    def do_rootfiles(mag, src):
        pat = re.compile(src["pattern"])
        for e in list_dir(src["repo"], src.get("branch", "main"), ""):
            m = pat.match(e.get("name", ""))
            if not m:
                continue
            ymd = m.group(1)
            if not ymd.startswith(a.year):
                continue
            isod = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:]}"
            ext = e["name"].rsplit(".", 1)[-1].lower()
            if ext in src.get("formats", ["epub"]) and ext in want:
                add(mag, isod, ext,
                    f"https://raw.githubusercontent.com/{src['repo']}/{src.get('branch','main')}/{e['name']}",
                    e.get("size", 0))

    def do_loose(mag, src):
        template = src["dest_template"]
        for f in list_dir(src["repo"], src.get("branch", "main"), src["dir"]):
            fname, ftype = f.get("name", ""), f.get("type")
            if ftype != "file":
                continue
            ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
            if ext not in src.get("formats", ["epub"]) or ext not in want:
                continue
            m = re.search(r"(20\d{2})", fname)
            if not m:
                continue
            name = template.format(year=m.group(1))
            dest = os.path.join(a.root, mag, a.year, f"{name}.{ext}")
            if dest in seen_dest:
                continue
            seen_dest.add(dest)
            rows.append((f["download_url"], dest, f.get("size", 0)))
            stat[mag][ext].add(name)

    dispatch = {"releases": do_releases, "dirtree": do_dirtree,
                "rootfiles": do_rootfiles, "loose": do_loose}
    for mag, mcfg in cfg["magazines"].items():
        if wanted and mag not in wanted:
            continue
        for src in mcfg.get("sources", []):
            try:
                dispatch[src["type"]](mag, src)
            except RuntimeError as e:
                print(f"[warn] {mag} <- {src.get('repo', src['type'])}: {e}")

    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        for url, dest, size in rows:
            fh.write(f"{url}\t{dest}\t{size}\n")

    print(f"清单: {a.out}  共 {len(rows)} 个文件 (formats={sorted(want)})")
    for mag in sorted(stat):
        parts = [f"{ext}:{len(dates)}期" for ext, dates in sorted(stat[mag].items())]
        all_names = set().union(*stat[mag].values()) if stat[mag] else set()
        rng = f"{min(all_names)} → {max(all_names)}" if all_names else "-"
        note = cfg["magazines"][mag].get("notes", "")
        print(f"  {mag}: {'+'.join(parts)}  ({rng})")
        if note:
            print(f"    · {note}")

if __name__ == "__main__":
    main()
