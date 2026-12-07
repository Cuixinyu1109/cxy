#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""成稿数值回查：从数据表重算全部关键数值，再与 docx / html 正文逐项比对。

用法:
    python verify_numbers.py --project . --docx report/report.docx
    python verify_numbers.py --project . --html report/report.html

做两件事:
    1) 正向：每个可重算的数值（样本数、均值、极值、分阶段、分维度）必须在正文中出现；
    2) 反向：正文里出现的 0.00~满分 的两位小数，必须能由数据表重算得出，
       否则标为“来源不明”——手抄、旧版本、拍脑袋的数都在这一步暴露。

退出码非 0 表示存在未通过项，可挂到 CI 或写稿流程里当闸门。
"""
import argparse
import csv
import json
import os
import re
import statistics as st
import sys


def pick(row, names, default=""):
    """按候选列名取值，兼容中文表头（日期/PMC指数）与英文表头。"""
    for n in names:
        v = row.get(n)
        if v not in (None, ""):
            return v
    return default


def read_csv(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def doc_text(path):
    if path.lower().endswith(".docx"):
        import docx
        d = docx.Document(path)
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                for c in row.cells:
                    parts.append(c.text)
        return "\n".join(parts)
    raw = open(path, encoding="utf-8", errors="ignore").read()
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", raw)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--docx", help="成品 .docx")
    ap.add_argument("--html", help="成品 .html")
    a = ap.parse_args()
    root = os.path.abspath(a.project)

    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    variables = cfg["variables"]
    idx = read_csv(os.path.join(root, "data", "pmc_index.csv"))
    if not idx:
        print("缺 data/pmc_index.csv")
        return 2

    n, full = len(idx), len(variables)
    pmcs = [float(pick(r, ["PMC", "PMC指数"])) for r in idx]
    expect = []                                   # [(原始数值, 出处说明)] 正向必查
    seen_why = {}
    allowed = set()                               # 反向放行：可由数据算出但正文未必引用

    def allow(v):
        allowed.add("%.2f" % float(v))

    def add(v, why):
        v = float(v)
        key = "%.4f" % v
        if key in seen_why:                       # 同值只留首个出处
            return
        seen_why[key] = why
        expect.append((v, why))

    add(st.mean(pmcs), "全样本 PMC 均值")
    add(st.pstdev(pmcs), "全样本 PMC 标准差")
    add(min(pmcs), "全样本 PMC 最小值")
    add(max(pmcs), "全样本 PMC 最大值")
    for v in variables:
        allow(st.mean([float(r[v["id"]]) for r in idx]))   # 维度均值未必逐一点到

    # 分阶段：均值、标准差、极值、各维均值，全部纳入可重算集合
    stages = cfg.get("stages", [])
    for s in stages:
        g = [float(pick(r, ["PMC", "PMC指数"])) for r in idx
             if s["start"] <= str(pick(r, ["date", "日期"]))[:4] <= s["end"]]
        if g:
            lab = s.get("label", "")
            add(st.mean(g), "%s PMC 均值" % lab)
            add(st.pstdev(g), "%s PMC 标准差" % lab)
            add(min(g), "%s PMC 最小值" % lab)
            add(max(g), "%s PMC 最大值" % lab)
            for i, v in enumerate(variables):
                add(st.mean([float(r[v["id"]]) for r in idx
                             if s["start"] <= str(pick(r, ["date", "日期"]))[:4] <= s["end"]]),
                    "%s %s 均值" % (lab, v["id"]))

    # 年度均值：年度演进图与文字常引用，按样本实际年份自动登记
    for y in sorted({str(pick(r, ["date", "日期"]))[:4] for r in idx}):
        g = [float(pick(r, ["PMC", "PMC指数"])) for r in idx
             if str(pick(r, ["date", "日期"]))[:4] == y]
        if g:
            allow(st.mean(g))

    # 直接吃表格里已算好的结果，避免重算口径与正文不一致
    for r in read_csv(os.path.join(root, "data", "stage_stats.csv")):
        for k, val in r.items():
            if k in ("阶段", "区间", "样本数") or not val:
                continue
            try:
                add(float(val), "stage_stats %s/%s" % (r.get("阶段", ""), k))
            except ValueError:
                pass

    # 单份政策：表格 4 会逐行列出指数与九维得分
    for r in idx:
        add(float(pick(r, ["PMC", "PMC指数"])), "政策 %s 的 PMC" % pick(r, ["id", "编号"]))
        for v in variables:
            add(float(r[v["id"]]), "政策 %s 的 %s" % (r["id"], v["id"]))

    # 敏感性只校验 PMC 均值：正文的敏感性表通常不列九个维度
    for r in read_csv(os.path.join(root, "data", "sensitivity.csv")):
        tag = "%s/%s" % (r.get("口径", ""), r.get("阶段", ""))
        # 各阶段均值必列；标准差通常只在“合计”行出现
        keys = ["PMC均值"] + (["PMC标准差"] if r.get("阶段") == "合计" else [])
        for k in keys:
            if r.get(k):
                add(float(r[k]), "敏感性 %s %s" % (tag, k))

    # 派生表（聚合、留一维度、构念效度）：只作反向放行，不要求正文逐一出现
    for fname in ("aggregation_summary.csv", "jackknife.csv",
                  "construct_validity.csv", "aggregation_scores.csv"):
        for r in read_csv(os.path.join(root, "data", fname)):
            for k, val in r.items():
                for m in re.findall(r"-?\d+(?:\.\d+)?", str(val or "")):
                    try:
                        allowed.add("%.2f" % float(m))
                    except ValueError:
                        pass

    extra = read_csv(os.path.join(root, "data", "extra_numbers.csv"))
    if extra:
        print("个案登记值（%d 条，按说明核对算法）：" % len(extra))
        for r in extra:
            try:
                allowed.add("%.2f" % float(r.get("数值", "")))
                print("  %-6s <- %s" % (r.get("数值", ""), r.get("说明", "")))
            except ValueError:
                pass

    doc_path = a.docx or a.html
    if not doc_path:
        print("未指定成品文件，仅列出可重算数值（%d 个）：" % len(expect))
        for v, why in sorted(expect):
            print("  %-6s <- %s" % ("%.2f" % v, why))
        return 0

    text = doc_text(os.path.abspath(doc_path))
    body = text.replace(",", "").replace("，", "")

    def forms(x):
        """同一数值的常见写法：两位、三位、去尾零（3.50 → 3.5）。"""
        two, three = "%.2f" % x, "%.3f" % x
        out = {two, three, two.rstrip("0").rstrip(".")}
        if two.startswith("0."):                  # 中文表格常写 .46 而非 0.46
            out.add(two[1:])
        return out

    miss = []
    for val, why in expect:
        if not any(f in body for f in forms(val)):
            miss.append((val, why))

    # 反向：正文中 0.00 以上的两位小数
    pat = re.compile(r"(?<![\d.])(\d{1,2}\.\d{2})(?![\d])")
    seen = {m.group(1) for m in pat.finditer(body)}
    # 差值可派生：正文里的“首末变化”“阶段差”多为两个可重算值之差，不算来源不明
    vals = sorted({round(v, 2) for v, _ in expect})
    derived = {"%.2f" % abs(a - b) for i, a in enumerate(vals) for b in vals[i + 1:]}
    unknown = []
    for s in sorted(seen):
        if float(s) > full + 0.01:
            continue
        if s not in {"%.2f" % v for v, _ in expect} and s not in derived and s not in allowed:
            unknown.append(s)

    print("=" * 66)
    print("正向校验：应出现 %d 个数值，缺失 %d 个" % (len(expect), len(miss)))
    for val, why in miss:
        print("  MISS %-6s  %s" % ("%.2f" % val, why))
    print("反向校验：正文共出现 %d 个取值范围合法的小数，无法由数据重算的 %d 个"
          % (len(seen), len(unknown)))
    if unknown:
        print("  " + "、".join(unknown))
        print("  说明：可能是图表读数、外部文献引用或旧版本残留——逐个确认，勿留不明数值。")
    print("样本数校验：正文出现 'n=%d' %s" % (n, "OK" if ("n=%d" % n) in body or str(n) in body else "MISS"))

    out = os.path.join(root, "data", "verify_report.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["方向", "数值", "出处/说明", "状态"])
        for val, why in expect:
            w.writerow(["正向", "%.2f" % val, why,
                        "缺失" if (val, why) in miss else "命中"])
        for s in unknown:
            w.writerow(["反向", s, "正文出现但无法从数据表重算", "来源不明"])
    print("明细 → %s" % out)
    print("=" * 66)
    return 1 if (miss or unknown) else 0


if __name__ == "__main__":
    sys.exit(main())
