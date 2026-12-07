#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""抓取政策原文、落盘快照、回填溯源字段（official_url / fetched_at / md5）。

用法:
    # 批量：每行 文件名<TAB>URL<TAB>标题<TAB>文号<TAB>发文机关<TAB>日期<TAB>层级
    python fetch_policy.py --batch batch.tsv --project .
    # 单条
    python fetch_policy.py --url https://... --name p01_xxx --project .

溯源约定（硬性）:
    1. corpus/<file>.txt 首三行写入来源、抓取时间、正文 md5；
    2. data/policy_meta.csv 同步回填，缺 md5 或 official_url 的行视为不合格样本；
    3. 重抓时 md5 变化即正文已变更，需人工确认后再覆盖。
"""
import argparse
import csv
import hashlib
import io
import os
import re
import sys
import time
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# 正文容器：按优先级尝试，取提取结果最长者
CONTAINERS = [
    r'<div[^>]*class="[^"]*pages_content[^"]*"[^>]*>(.*?)</div>\s*(?:</div>|<div)',
    r'<div[^>]*id="UCAP-CONTENT"[^>]*>(.*?)</div>',
    r'<div[^>]*id="zoom"[^>]*>(.*?)</div>',
    r'<td[^>]*class="[^"]*b12c[^"]*"[^>]*>(.*?)</td>',
    r'<div[^>]*class="[^"]*(?:article|content|detail|text)[^"]*"[^>]*>(.*?)</div>\s*</div>',
    r'<article[^>]*>(.*?)</article>',
]

META_HEADER = ["id", "file", "title", "issuer", "doc_no", "date", "level",
               "doctype", "tier", "official_url", "fetch_url", "fetched_at",
               "md5", "source_note"]


def fetch_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                              "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read(), r.headers.get("Content-Type", "")


def decode(raw, ctype=""):
    if raw[:4] == b"%PDF":
        return None  # 交给 pdf 分支
    for enc in ("utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def pdf_text(raw):
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        pages = [(p.extract_text() or "") for p in reader.pages]
        return "\n".join(pages)
    except Exception as e:
        print("  PDF 解析失败:", e)
        return ""


def html_to_text(fragment):
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|li|tr|h[1-6]|td)>", "\n", s)
    s = re.sub(r"(?s)<[^>]+>", "", s)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&ldquo;", "“"), ("&rdquo;", "”"), ("&mdash;", "—"), ("&middot;", "·")):
        s = s.replace(a, b)
    s = re.sub(r"[ \t\u3000]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def extract(html):
    best = ""
    for pat in CONTAINERS:
        for m in re.finditer(pat, html, re.S | re.I):
            t = html_to_text(m.group(1))
            if len(t) > len(best):
                best = t
    if len(best) < 500:                       # 兜底整页
        t = html_to_text(html)
        if len(t) > len(best):
            best = t
    return best


def norm_body(text):
    """规范化正文后再算 md5，避免空白差异造成假变更。"""
    t = re.sub(r"\s+", " ", text).strip()
    return t


def md5_of(text):
    return hashlib.md5(norm_body(text).encode("utf-8")).hexdigest()


def load_meta(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def save_meta(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=META_HEADER)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in META_HEADER})


def next_id(rows, idx):
    used = {r["id"] for r in rows if r.get("id")}
    n = idx
    while "P%02d" % n in used:
        n += 1
    return "P%02d" % n


def read_batch(path):
    jobs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            p = [x.strip() for x in line.split("\t")]
            if len(p) >= 2 and p[1].startswith("http"):
                jobs.append(p + [""] * (7 - len(p)))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".", help="项目根目录（含 corpus/ 与 data/）")
    ap.add_argument("--batch")
    ap.add_argument("--url")
    ap.add_argument("--name")
    ap.add_argument("--out", help="正文目录，缺省 <project>/corpus")
    ap.add_argument("--force", action="store_true", help="md5 变化时强制覆盖")
    a = ap.parse_args()

    root = os.path.abspath(a.project)
    corpus = a.out or os.path.join(root, "corpus")
    os.makedirs(corpus, exist_ok=True)
    meta_path = os.path.join(root, "data", "policy_meta.csv")
    rows = load_meta(meta_path)
    by_url = {r["official_url"]: r for r in rows if r.get("official_url")}

    jobs = read_batch(a.batch) if a.batch else [[a.name or "policy", a.url, "", "", "", "", ""]]
    ok = thin = fail = skip = 0

    for i, (fname, url, title, doc_no, issuer, date, level) in enumerate(jobs, 1):
        try:
            raw, ctype = fetch_bytes(url)
            text = pdf_text(raw) if raw[:4] == b"%PDF" else extract(decode(raw, ctype) or "")
            if not text or len(text) < 200:
                print("THIN %6s %s <- %s" % (len(text or ""), fname, url))
                thin += 1
                continue

            digest = md5_of(text)
            path = os.path.join(corpus, fname + ".txt")
            if os.path.exists(path):
                old = open(path, encoding="utf-8").read()
                m = re.search(r"# md5: (\w+)", old)
                if m and m.group(1) == digest:
                    print("SAME %6d  %s（正文与已有快照一致，跳过）" % (len(text), fname))
                    skip += 1
                    continue
                if m and not a.force:
                    print("WARN %6d  %s 正文已变更（%s -> %s），未覆盖；确认后加 --force"
                          % (len(text), fname, m.group(1)[:8], digest[:8]))
                    skip += 1
                    continue

            with open(path, "w", encoding="utf-8") as f:
                f.write("# 来源: %s\n# 抓取时间: %s\n# md5: %s\n\n%s\n"
                        % (url, time.strftime("%Y-%m-%d %H:%M"), digest, text))

            rec = by_url.get(url) or (rows[i - 1] if i - 1 < len(rows) and not rows[i - 1].get("official_url") else {})
            rec.setdefault("id", next_id(rows, len(rows) + 1))
            rec.update({
                "file": fname, "title": title or rec.get("title", ""),
                "issuer": issuer, "doc_no": doc_no, "date": date, "level": level,
                "official_url": url, "fetch_url": url,
                "fetched_at": time.strftime("%Y-%m-%d %H:%M"),
                "md5": digest, "source_note": rec.get("source_note", "official"),
            })
            if rec not in rows:
                rows.append(rec)
            by_url[url] = rec
            print("OK   %6d  %s  md5=%s" % (len(text), fname, digest[:8]))
            ok += 1
        except Exception as e:
            print("FAIL       %s <- %s  (%s)" % (fname, url, e))
            fail += 1

    save_meta(meta_path, rows)
    print("\n抓取完成：成功 %d，薄弱 %d，跳过 %d，失败 %d；元数据 %d 行 → %s"
          % (ok, thin, skip, fail, len(rows), meta_path))
    if thin:
        print("提示：文本短于 200 字的多为动态渲染页或扫描件，需另找静态链接或手动补录。")


if __name__ == "__main__":
    main()
