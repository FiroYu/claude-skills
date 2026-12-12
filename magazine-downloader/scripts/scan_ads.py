# -*- coding: utf-8 -*-
"""广告植入扫描: 遍历目录下所有 epub(全部内页)/pdf(前12页), 输出报告。

用法: py -I scan_ads.py [--root "D:\\外刊"]
已知误报: 正文提及 "patreon"(文章内容), 见 SKILL.md 说明。
"""
import argparse, io, os, re, sys, zipfile

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

KEYWORDS = [
    "公众号", "打赏", "赞赏", "网盘", "百度网盘", "夸克", "阿里云盘",
    "关注我们", "订阅我们", "扫码", "二维码", "更多资源", "免费领",
    "英阅", "ereader", "duokan", "多看阅读", "t.me/", "patreon",
    "更多杂志", "外刊下载", "高清PDF", "持续更新", "优质App", "app推荐",
]
TEXT_EXT = (".html", ".xhtml", ".htm", ".txt")
LIKELY_FALSE_POSITIVE = {"patreon"}  # 正文提及社交平台, 非植入广告

def scan_epub(path):
    z = zipfile.ZipFile(path)
    bad = []
    for name in z.namelist():
        if "ad_page" in name.lower():
            bad.append((name, "ad_page文件名"))
            continue
        if not name.lower().endswith(TEXT_EXT):
            continue
        try:
            text = z.read(name).decode("utf-8", errors="ignore")
        except Exception:
            continue
        plain = re.sub(r"<[^>]+>", " ", text).lower()
        for kw in KEYWORDS:
            if kw.lower() in plain:
                bad.append((name, kw))
    return bad

def scan_pdf(path):
    from pypdf import PdfReader
    r = PdfReader(path)
    bad = []
    for i, page in enumerate(r.pages[:12]):
        try:
            text = (page.extract_text() or "").lower()
        except Exception:
            continue
        for kw in KEYWORDS:
            if kw.lower() in text:
                bad.append((f"page{i+1}", kw))
    return bad

def snippet(path, inner, kw):
    try:
        if path.lower().endswith(".epub"):
            z = zipfile.ZipFile(path)
            text = z.read(inner).decode("utf-8", errors="ignore")
            plain = re.sub(r"<[^>]+>", " ", text)
        else:
            from pypdf import PdfReader
            pg = PdfReader(path).pages[int(inner.replace("page", "")) - 1]
            plain = pg.extract_text() or ""
        flat = re.sub(r"\s+", " ", plain)
        i = flat.lower().find(kw.lower())
        return flat[max(0, i - 60): i + 80]
    except Exception:
        return "(无法提取上下文)"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"D:\外刊")
    a = ap.parse_args()
    n, hits = 0, []
    for dirpath, _, files in os.walk(a.root):
        for fn in sorted(files):
            p = os.path.join(dirpath, fn)
            ext = fn.rsplit(".", 1)[-1].lower()
            if ext == "epub":
                n += 1
                try:
                    bad = scan_epub(p)
                except Exception as e:
                    hits.append((p, [("损坏", str(e))])); continue
                if bad:
                    hits.append((p, bad))
            elif ext == "pdf":
                n += 1
                try:
                    bad = scan_pdf(p)
                except Exception as e:
                    hits.append((p, [("损坏", str(e))])); continue
                if bad:
                    hits.append((p, bad))
    print(f"扫描文件数: {n}")
    if not hits:
        print("结论: 全部干净, 未发现广告/推广植入")
        return
    real, falsepos = [], []
    for p, bad in hits:
        kws = {kw for _, kw in bad}
        (falsepos if kws <= LIKELY_FALSE_POSITIVE else real).append((p, bad))
    if real:
        print(f"发现可疑 {len(real)} 个文件:")
        for p, bad in real:
            print(f"  {p}")
            for name, kw in bad[:5]:
                print(f"      [{kw}] {name}: ...{snippet(p, name, kw)[:100]}...")
    if falsepos:
        print(f"疑似误报 {len(falsepos)} 个(仅命中 patreon, 需人工核实上下文):")
        for p, bad in falsepos:
            name, kw = bad[0]
            print(f"  {p}")
            print(f"      ...{snippet(p, name, kw)[:110]}...")

if __name__ == "__main__":
    main()
