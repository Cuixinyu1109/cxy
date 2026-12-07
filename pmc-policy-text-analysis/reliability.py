#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""双编码一致性检验：一致率、Cohen's kappa、Krippendorff's alpha。

用途（三选一，同一套算法）:
    1) 双人独立赋值    两份人工赋值表 → 编码者间信度
    2) 规则 vs LLM     规则分 + llm_assist.py 回填的 LLM 分 → 方法间一致率
    3) 口径宽严对比    严口径分 + 宽口径分 → 赋值口径敏感性

用法:
    python reliability.py --a data/scores.csv --b data/llm_scores.csv
    python reliability.py --a a.csv --b b.csv --out data/reliability.csv --ordinal

输入: 两份宽表，均含 id 列与若干 0/1（或有序等级）列，按 id 对齐。
输出: reliability.csv（逐变量）、reliability_revise.csv（须修订条目）、reliability_note.md（可直接进报告的表述）

判定阈值（Landis & Koch 1977；Krippendorff 2004 建议 alpha >= 0.80 才可下结论）:
    kappa >= 0.80        可靠，可直接用于结论
    0.67 <= kappa < 0.80 可接受，须标注为探索性
    kappa < 0.67         不可接受，修订编码簿后重编，不得进入结论
"""
import argparse
import csv
import os
import re
import sys


def read_table(path):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit("空表：%s" % path)
    return rows


def is_item_col(c):
    return re.match(r"^X\d+[a-zA-Z]?$", c or "") is not None


def to_num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def align(rows_a, rows_b, cols):
    a = {r["id"]: r for r in rows_a if r.get("id")}
    b = {r["id"]: r for r in rows_b if r.get("id")}
    ids = [r["id"] for r in rows_a if r.get("id") in b]
    pairs = []
    for i in ids:
        for c in cols:
            x, y = to_num(a[i].get(c)), to_num(b[i].get(c))
            if x is None or y is None:
                continue
            pairs.append((i, c, x, y))
    return ids, pairs


def kappa_binary(vals):
    """vals: [(x, y), ...]。返回 Cohen's kappa，无法定义时 None。"""
    n = len(vals)
    if n == 0:
        return None
    po = sum(1 for x, y in vals if x == y) / n
    levels = sorted({x for x, _ in vals} | {y for _, y in vals})
    pe = 0.0
    for k in levels:
        pa = sum(1 for x, _ in vals if x == k) / n
        pb = sum(1 for _, y in vals if y == k) / n
        pe += pa * pb
    if pe >= 1.0:
        return None
    return (po - pe) / (1.0 - pe)


def krippendorff(vals, ordinal=False):
    """两编码者 Krippendorff's alpha（名义/有序）。

    名义: d2 = 0/1；有序: d2 = (跨越等级频数 - 两端各半)^2。
    alpha = 1 - Do/De，Do 为各单元距离均值，De 由边际频数给出。
    """
    n_units = len(vals)
    if n_units == 0:
        return None
    levels = sorted({x for x, _ in vals} | {y for _, y in vals})
    if len(levels) < 2:
        return None
    idx = {v: i for i, v in enumerate(levels)}
    margin = {v: 0.0 for v in levels}
    for x, y in vals:
        margin[x] += 1.0
        margin[y] += 1.0
    total = sum(margin.values())
    if total < 2:
        return None

    def d2(c, k):
        if c == k:
            return 0.0
        if not ordinal:
            return 1.0
        lo, hi = sorted((idx[c], idx[k]))
        span = sum(margin[levels[g]] for g in range(lo, hi + 1))
        return (span - (margin[c] + margin[k]) / 2.0) ** 2

    do = sum(d2(x, y) for x, y in vals) / n_units
    de = sum(margin[c] * margin[k] * d2(c, k)
             for c in levels for k in levels) / (total * (total - 1))
    if de == 0:
        return None
    return 1.0 - do / de


def verdict(k):
    if k is None:
        return "不可计算"
    if k >= 0.80:
        return "可靠"
    if k >= 0.67:
        return "可接受（探索性）"
    return "不可接受"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="编码者 A / 方法 A 的宽表")
    ap.add_argument("--b", required=True, help="编码者 B / 方法 B 的宽表")
    ap.add_argument("--out", default=None, help="逐变量结果 CSV（默认与 A 同目录）")
    ap.add_argument("--ordinal", action="store_true", help="按有序等级计算 alpha（默认名义）")
    ap.add_argument("--label-a", default="A")
    ap.add_argument("--label-b", default="B")
    a = ap.parse_args()

    rows_a, rows_b = read_table(a.a), read_table(a.b)
    cols = [c for c in rows_a[0].keys() if is_item_col(c) and c in rows_b[0]]
    if not cols:
        sys.exit("两份表没有共同的二级变量列（列名需形如 X1a）")

    ids, pairs = align(rows_a, rows_b, cols)
    if len(ids) < 3:
        sys.exit("按 id 对齐后样本不足 3 份：检查两份表的 id 是否一致")

    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.a)), "reliability.csv")
    per_var, revise = [], []
    for c in cols:
        v = [(p[2], p[3]) for p in pairs if p[1] == c]
        if not v:
            continue
        agree = sum(1 for x, y in v if x == y)
        po = agree / len(v)
        k = kappa_binary(v)
        al = krippendorff(v, ordinal=a.ordinal)
        per_var.append(dict(变量=c, 样本数=len(v), 一致数=agree, 一致率="%.1f%%" % (100 * po),
                            kappa="%.3f" % k if k is not None else "-",
                            alpha="%.3f" % al if al is not None else "-",
                            判定=("可靠（完全一致，κ 无定义）" if (k is None and po >= 1.0)
                                  else verdict(k))))
        if k is None:
            # κ 无定义有两种成因：双方完全一致（无变异，属正常），或期望一致为 0（罕见，需人看）
            if po < 1.0:
                revise.append(dict(变量=c, kappa="-", 一致率="%.1f%%" % (100 * po),
                                   处置="κ 无法计算（期望一致为 0），须人工复核该条"))
        elif k < 0.67:
            revise.append(dict(变量=c, kappa="%.3f" % k,
                               一致率="%.1f%%" % (100 * po), 处置="修订编码簿后重编该条"))

    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["变量", "样本数", "一致数", "一致率", "kappa", "alpha", "判定"])
        w.writeheader()
        w.writerows(per_var)

    allpairs = [(p[2], p[3]) for p in pairs]
    po_all = sum(1 for x, y in allpairs if x == y) / len(allpairs)
    k_pool = kappa_binary(allpairs)
    k_list = [kappa_binary([(p[2], p[3]) for p in pairs if p[1] == c]) for c in cols]
    k_list = [k for k in k_list if k is not None]
    al_all = krippendorff(allpairs, ordinal=a.ordinal)

    print("=" * 66)
    print("双编码一致性：%s（%d 份） vs %s；共同变量 %d 条，单元格 %d"
          % (a.label_a, len(ids), a.label_b, len(cols), len(allpairs)))
    print("  总体一致率        %.1f%%" % (100 * po_all))
    print("  kappa（合并）     %s   %s" % ("%.3f" % k_pool if k_pool is not None else "-", verdict(k_pool)))
    print("  kappa（逐条均值） %s" % ("%.3f" % (sum(k_list) / len(k_list)) if k_list else "-"))
    print("  Krippendorff alpha（%s） %s"
          % ("有序" if a.ordinal else "名义", "%.3f" % al_all if al_all is not None else "-"))
    print("-" * 66)
    for r in sorted(per_var, key=lambda x: float(x["kappa"].replace("-", "0"))):
        flag = "!" if r["判定"].startswith("不可") else " "
        print("  %s %-6s 一致率 %5s  kappa %s  %s"
              % (flag, r["变量"], r["一致率"], r["kappa"], r["判定"]))
    print("=" * 66)

    if revise:
        rp = os.path.join(os.path.dirname(out), "reliability_revise.csv")
        with open(rp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["变量", "kappa", "一致率", "处置"])
            w.writeheader()
            w.writerows(revise)
        print("  %d 条进入修订清单：%s" % (len(revise), rp))

    note = os.path.join(os.path.dirname(out), "reliability_note.md")
    with open(note, "w", encoding="utf-8") as f:
        f.write("<!-- 由 reliability.py 生成，数值随数据更新，勿手改 -->\n\n")
        f.write("对 %d 份政策、%d 个二级变量共 %d 个赋值单元作双编码一致性检验，"
                "总体一致率 %.1f%%，Cohen's kappa 为 %s，Krippendorff's alpha 为 %s，达到「%s」标准。"
                % (len(ids), len(cols), len(allpairs), 100 * po_all,
                   "%.3f" % k_pool if k_pool is not None else "不可计算",
                   "%.3f" % al_all if al_all is not None else "不可计算", verdict(k_pool)))
        if revise:
            f.write("kappa 低于 0.67 或无法计算的条目共 %d 项，已列入修订清单，"
                    "相关结论按探索性处理。\n" % len(revise))
        else:
            f.write("未出现 kappa 低于 0.67 的条目。\n")
        f.write("逐变量结果见附表。\n")
    print("  报告可用表述：%s" % note)
    print("  逐变量结果：%s" % out)


if __name__ == "__main__":
    main()
